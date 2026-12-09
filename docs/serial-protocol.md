# Serial protocol: gateway → laptop

Interface contract between the gateway firmware and the [frame logger](../gateway-logger/README.md), decided in
[D9](decisions.md). The gateway sends one text line per event over USB serial (virtual COM port,
[architecture.md](architecture.md)). The gateway does not decode the frame; the logger decodes it
([frame-format.md](frame-format.md)) and adds the laptop time stamp.

## Serial settings

115200 baud, 8 data bits, no parity, 1 stop bit, no flow control. ASCII text; every line ends with `\n`. The logger
also accepts `\r\n`.

## Lines

| Starts with | Kind | Logger |
|---|---|---|
| `F,` | frame line | decodes the frame and writes one row to `frames.csv` (if parseable; otherwise kept in the raw serial log only) |
| `#` | diagnostic line | keeps it in the raw serial log only |
| anything else | malformed line | keeps it in the raw serial log only |

The logger keeps **every** received line unchanged in the raw serial log of the run ([data-model.md](data-model.md)).

### Frame line

```
F,<rssi>,<snr>,<auth>,<frame>
```

| Field | Content |
|---|---|
| `rssi` | RSSI of the frame in dBm, with one decimal (the radio has steps of 0.5 dB), e.g. `-87.5` |
| `snr` | SNR of the frame in dB, with two decimals (steps of 0.25 dB), e.g. `6.25` or `-9.75` |
| `auth` | authentication result: `none` (no tag check, M1 and M2), `ok`, `bad_tag` or `replay` |
| `frame` | the received bytes unchanged, as lower-case hex without separators |

The numbers are written with integer arithmetic, so the firmware needs no floating-point `printf`.

### Diagnostic lines

| Line | When |
|---|---|
| `# start role=gateway fw=<git commit hash>` | after every start-up of the gateway |
| `# crc_error rssi=<rssi> snr=<snr>` | the radio received a frame with a wrong CRC; it is not forwarded |
| `# overflow dropped=<n>` | `n` lines were dropped because the transmit buffer was full |
| `# radio_error` | the radio could not be set up or stopped answering; sent once, then the gateway receives nothing until it is started again |

New diagnostic lines may be added without a decision, as long as they start with `#`.

The version in the start line is the output of `git describe --always --dirty --exclude=*` when the firmware was
built: the abbreviated commit hash, followed by `-dirty` if the build had uncommitted changes. If git was not
available, `firmware/CMakeLists.txt` sets `unknown` instead (D16). Only a plain commit hash identifies the code on the board; the logger records the other two
values unchanged and warns that the run is not for a measurement
([firmware/README.md](../firmware/README.md#flashing), *Which commit is flashed*).

## Errors

- A frame with a correct radio CRC is always sent as a frame line, whatever its length or content. The logger decides
  whether it is valid (for example wrong length or unknown message type) and records the reason in `reject_reason`.
- A wrong CRC and a buffer overflow are reported as diagnostic lines (see above).

## Examples

The logger tests use these lines; the frames are the examples of [frame-format.md](frame-format.md#examples).

```
# start role=gateway fw=1a2b3c4
F,-87.5,6.25,none,01000101050000000100b40a9411a0860100e40c
F,-91.0,-2.50,none,01000101060000000204b50a8a11e02e0000e20c
# crc_error rssi=-118.0 snr=-9.75
# overflow dropped=3
```
