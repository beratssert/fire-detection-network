# Design decisions

One row per decision that more than one team member depends on: the interface contracts between firmware, gateway,
logger and analysis, and the shared tools. An open decision is filled in by a pull request that also updates the
document it affects; the rules are in [WORKFLOW.md](../management/WORKFLOW.md#interface-contracts). Until a decision is
made, code must not assume an answer.

| ID | Decision | Affects | Status | Decision and reason | Pull request |
|---|---|---|---|---|---|
| D1 | Python version for new code | logger, analysis, scripts | decided | Python 3.12; `poster/` stays on 3.9 with its pinned packages. 3.9 is no longer supported. | initial set-up |
| D2 | Merge method of pull requests | everyone | decided | *Rebase and merge*: atomic, tested commits stay one by one in a linear history. | initial set-up |
| D3 | Test run ID format | logger, analysis, `data/` | decided | `<UTC start>_<site>_<number>` ([data-model.md](data-model.md)); allowed as a folder name on every system. | initial set-up |
| D4 | Byte layout and byte order of the 12-byte data field | firmware, logger | decided | Little endian; message type, alarm flags, temperature, humidity, gas resistance, battery voltage; a 1-byte hop count in the header (28 B frame, 20 B before M3) ([frame-format.md](frame-format.md)). Reason: no byte swapping on the STM32; the fields follow `frames.csv`; a relay changes the hop count, so it cannot be in the authenticated data, and the extra byte does not change the airtime at SF7–SF10 and SF12. | #23 |
| D5 | Bytes authenticated as associated data (AAD) in AES-256-CCM | firmware, logger | open | | |
| D6 | Key derivation function (master key + node ID → node key) | firmware, gateway, key tools | open | | |
| D7 | How keys are loaded onto the boards and the gateway | firmware, key tools | open | | |
| D8 | Format and authentication of the synchronisation beacon | firmware | open | | |
| D9 | Gateway → laptop serial protocol | gateway firmware, logger | decided | 115200 baud 8N1, one line per event: `F,<rssi>,<snr>,<auth>,<frame hex>` for frames, `#` for diagnostics; the logger keeps every line in a raw serial log ([serial-protocol.md](serial-protocol.md)). Reason: frames are decoded in one place (the logger), and the raw bytes stay available if a decoding error is found later. | #23 |
| D10 | Format and location of shared test vectors | firmware tests, logger tests | open | | |
| D11 | Types and units of the `frames.csv` columns and `run.json` fields | logger, analysis | decided | Units °C, %RH, Ω, V, dBm, dB; codes and alarm flags as in the frame; UTC ISO 8601 time stamps; empty field (CSV) or `null` (JSON) for a missing value; added `raw_frame` column, `serial.log` and the radio settings and versions in `run.json` ([data-model.md](data-model.md)). Reason: raw files are never edited, so every row must be traceable and decodable again. | #23 |
| D12 | Firmware build system and tool versions | firmware, CI | decided | STM32CubeMX-generated CMake project, built with CMake, Ninja and `arm-none-eabi-gcc`; any editor; flashing with STM32CubeProgrammer over ST-LINK/V2. Exact versions are pinned in [firmware/README.md](../firmware/README.md) (#25) and used by everyone and CI. Reason: the same command-line build on Windows, macOS, Linux and CI, and the host tests use the same CMake. | #23 |
| D13 | Radio settings | node firmware, gateway firmware, analysis | decided | 868.1 MHz, SF7, 125 kHz, CR 4/5, 8-symbol preamble, explicit header, CRC on, private sync word 0x12, 14 dBm ([firmware/README.md](../firmware/README.md#radio-settings)). Reason: the node and the gateway must use the same settings, and the values of the preliminary model keep the measurements comparable with it; the private sync word keeps frames of public LoRaWAN networks out of the logs. | #23 |
| D14 | `reject_reason` order and unparseable frame lines | logger, analysis | decided | Rejection order is `length` → `bad_tag` → `replay` → `msg_type`; frame lines that cannot be parsed (odd hex digits, unknown `auth`, non-finite RSSI or SNR) stay in `serial.log` only with no row in `frames.csv` ([data-model.md](data-model.md#framescsv)). Reason: a wrong-length frame cannot be checked and an unauthenticated payload cannot be trusted, so length and authentication precede content checks; an unparseable serial line has no valid fields to fill and is preserved raw in `serial.log`. | #35 |

Status values: open, decided, replaced (by a newer row; the old row stays).
