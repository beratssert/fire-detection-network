"""Command line entry point of the frame logger."""

from __future__ import annotations

import argparse
import signal
import sys
from dataclasses import replace
from pathlib import Path
from threading import Event

from .config import FIELDS, load_config, resolve_metadata
from .frame_codec import evaluate_frame
from .run_id import generate_run_id
from .run_store import RunStore, current_logger_version
from .serial_line import (
    classify_line,
    firmware_version_from_diagnostic,
    firmware_version_warning,
    parse_frame_line,
)
from .serial_reader import SerialPortLost, open_serial, read_lines
from .timeutil import utc_now

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "data" / "runs"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read the gateway over serial and write one run folder.")
    parser.add_argument("--port", required=True, help="serial port of the gateway, e.g. /dev/ttyACM0")
    parser.add_argument("--config", type=Path, help="JSON file with the run metadata")
    parser.add_argument("--run-id", help="run ID; generated from the start time and site when omitted")
    parser.add_argument("--site", choices=("lab", "campus", "forest"))
    parser.add_argument("--placement", choices=("trunk_2.5m", "ground"))
    parser.add_argument("--spreading-factor", type=int)
    parser.add_argument("--bandwidth-khz", type=int)
    parser.add_argument("--coding-rate")
    parser.add_argument("--tx-power-dbm", type=int)
    parser.add_argument("--distance-m", type=float)
    parser.add_argument("--topology")
    parser.add_argument("--firmware-version")
    parser.add_argument("--notes")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="parent folder of the run folders")
    return parser


def main(
    argv: list[str] | None = None,
    *,
    port=None,
    stop_event: Event | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config) if args.config else {}
        cli_values = {field: getattr(args, field.replace("-", "_")) for field in FIELDS}
        metadata = resolve_metadata(config, cli_values)
    except ValueError as error:
        parser.error(str(error))

    start = utc_now()
    run_id = metadata.run_id
    if run_id is None:
        if metadata.site is None:
            parser.error("--site or --run-id is required")
        try:
            run_id = generate_run_id(start, metadata.site, args.out)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    else:
        run_id_site = run_id.split("_")[1]
        if metadata.site is None:
            metadata = replace(metadata, site=run_id_site)
        elif metadata.site != run_id_site:
            parser.error(f"--site {metadata.site!r} disagrees with run ID site {run_id_site!r}")

    if port is None:
        try:
            serial_port = open_serial(args.port)
        except OSError as error:
            parser.error(f"cannot open serial port {args.port}: {error}")
    else:
        serial_port = port

    try:
        try:
            store = RunStore(
                args.out / run_id,
                run_id=run_id,
                metadata=metadata,
                start_utc=start,
                logger_version=current_logger_version(),
            )
        except OSError as error:
            parser.error(str(error))

        stop = stop_event or Event()
        if stop_event is None:
            _install_signal_handlers(stop)

        warned_versions: set[str] = set()

        def warn_about_firmware_version(version: str | None) -> None:
            # Once per version, whether it comes from the configuration or a start line.
            if version is None or version in warned_versions:
                return
            warned_versions.add(version)
            warning = firmware_version_warning(version)
            if warning:
                print(f"warning: {warning}", file=sys.stderr)

        warn_about_firmware_version(metadata.firmware_version)

        def handle_line(raw: bytes) -> None:
            line = raw.rstrip(b"\r\n")
            rx_time = utc_now()
            store.write_serial(line, rx_time)

            if not raw.endswith(b"\n"):
                return

            kind = classify_line(line)
            if kind == "diagnostic":
                version = firmware_version_from_diagnostic(line)
                if version:
                    configured_version = metadata.firmware_version
                    if configured_version is not None and version != configured_version:
                        print(
                            f"warning: configured firmware_version {configured_version!r} does not match "
                            f"gateway firmware {version!r}",
                            file=sys.stderr,
                        )
                    store.set_firmware_version(version)
                    warn_about_firmware_version(version)
                return
            if kind != "frame":
                return

            parsed = parse_frame_line(line)
            if parsed is None:
                return

            decoded, reject_reason = evaluate_frame(parsed.frame, parsed.auth)
            store.write_frame(
                rx_time=rx_time,
                rssi=parsed.rssi,
                snr=parsed.snr,
                auth=parsed.auth,
                frame_hex=parsed.frame_hex,
                decoded=decoded,
                reject_reason=reject_reason,
            )

        read_error: SerialPortLost | None = None
        try:
            read_lines(serial_port, stop.is_set, handle_line)
        except KeyboardInterrupt:
            pass
        except SerialPortLost as error:
            read_error = error
        finally:
            store.close(utc_now())
    finally:
        try:
            serial_port.close()
        except OSError:
            pass

    if read_error is not None:
        print(
            f"error: serial port {args.port} lost during the run: {read_error}; "
            f"the run folder {store.run_dir} is closed",
            file=sys.stderr,
        )
        return 1

    return 0


def _install_signal_handlers(stop: Event) -> None:
    def request_stop(signum, frame) -> None:
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, request_stop)


if __name__ == "__main__":
    sys.exit(main())
