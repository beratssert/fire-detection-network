# Gateway logger

Laptop-side Python program: reads the gateway board over USB serial, adds a laptop time stamp, decodes parsed frame
lines and writes one row per parsed frame line to `data/runs/<run_id>/frames.csv`, every received line (including
unparseable lines) to `serial.log`, plus the run metadata (`run.json`).
The serial port is a command-line parameter, because its name differs between systems (for example `COM3` on Windows,
`/dev/ttyACM0` or `/dev/ttyUSB0` on Linux, `/dev/cu.*` on macOS). Paths are built with `pathlib`.

See [data-model.md](../docs/data-model.md), [serial-protocol.md](../docs/serial-protocol.md) and
[frame-format.md](../docs/frame-format.md).

## Usage

`python` below is the Python of `.venv`, which `scripts/setup.sh` creates and fills; activate it first in every new
terminal, from the repository root: `source .venv/bin/activate` (Git Bash on Windows: `source .venv/Scripts/activate`).

Run it from this folder, or put `gateway-logger/` on `PYTHONPATH`:

```bash
cd gateway-logger
python -m gateway_logger --port /dev/ttyACM0 \
  --config config.example.json \
  --run-id 20261205T1430Z_lab_01
```

From the repository root:

```bash
PYTHONPATH=gateway-logger python -m gateway_logger --port /dev/ttyACM0 \
  --config gateway-logger/config.example.json
```

- `--port` is required; the serial settings are fixed by D9 (115200 8N1).
- `--config` is optional; its values are overridden by the command line.
- `--run-id` is optional. Without it the logger builds `<UTC start>_<site>_<number>` from `--site` and the free
  number in `--out` (D3).
- `--out` defaults to the repository's `data/runs`, independent of the current folder.
- Ctrl+C or SIGTERM flushes the files and writes `end_utc` to `run.json`.
- The gateway start line `# start role=gateway fw=<hash>` fills `firmware_version` when it was not given on the
  command line or in the config. If it differs from a configured version, the logger warns on stderr and records
  the gateway-reported version.
- A firmware version `<hash>-dirty` or `unknown` (from the start line or configured) is recorded as it is, with one
  warning on stderr per value: such a firmware is not one commit, so the run is not for a measurement (D16).

The example config is [`config.example.json`](config.example.json). Copy it outside the repository for a real run if
the values are specific to that run; keep only templates in the repository.

## Output

- `serial.log`: every received line, unchanged, in binary form with the laptop time stamp.
- `frames.csv`: one row per parsed frame line, with the columns and units of D11 and rejection rules of D14
  (unparseable frame lines stay in `serial.log` only). A rejected frame is still written; fields that cannot be decoded
  are empty.
- `run.json`: the run metadata of D11, written at the start and updated on exit.

`pyserial==3.5` is installed by `scripts/setup.sh` through `requirements-dev.txt`.
