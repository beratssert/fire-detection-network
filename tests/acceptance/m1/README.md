# Acceptance test of M1

Before M1 (single link and logger, [MILESTONES.md](../../../management/MILESTONES.md)) was merged into `main`, it was
tested as a whole on real boards, from the point of view of someone who had not developed it.

**Result: all 15 required tests passed.** Of the 9 other tests, 8 passed and 1 was not done (T21, left to M4).

## How it was tested

- **Plan written before testing, from the documents only.** A separate Claude Code session that had no part in the
  development wrote the test plan from the documents of the repository (README files, `docs/`, `MILESTONES.md`) without
  reading the code, the existing tests or earlier runs. Every expected result was fixed before the test was run and
  names the document it comes from. Questions the documents do not answer are listed as findings.
- **Review of the plan.** Before testing, the plan was reviewed: commands were fixed, the time tolerance of T15 was
  set from the clock data sheet, the expected result of T11 was taken from #20, and T08 was given the method and the
  tolerance written in #21 before that measurement.
- **Tools without the code.** The same session wrote the fake gateway in this folder, again without reading the code.
- **Run.** On 11.12.2026 by Hanifi Berat Sert with Claude Code, on commit `f0ce83f` of `milestone/m1-single-link`, in a
  fresh clone. Boards ([STATUS.md](../../../management/STATUS.md#hardware)): board 3 gateway, board 4 node 1, board 1
  node 2 (T22, T23); all with antennas, indoors, the gateway on the laptop and the nodes on USB chargers in other
  sockets. Commands were run by Claude Code; what the viewer showed was checked by eye.

**Pass criterion:** M1 is merged into `main` only if T01–T15 all pass on the same commit. The plan fixed three
tolerances that the documents do not give: frame times ±10 s in the first 10 minutes and ±75 s at minute 60 (clock
error of the board, data sheet DS13105), no lost frame on a single link a few metres long, and the live viewer showing
a new frame within 5 s.

## Results

| ID | Test | Expected (short) | Result |
|---|---|---|---|
| T01 | Set-up in a fresh clone | `setup.sh`, `test.sh` and the viewer tests pass, nothing skipped, clean `git status` | passed |
| T02 | Build of both roles | node and gateway firmware build from the commit without warnings | passed |
| T03 | Flashing; start lines | `# start role=gateway fw=f0ce83f` and `# start role=node id=1 fw=f0ce83f radio=ok`; LEDs blink | passed |
| T04 | First frames and alarm types | exactly 5 frames at minutes 0, 2, 4, 8, 10 with flags 0, 1, 3, 1, 7 | passed |
| T05 | Live viewer | green on the heartbeat, red on every alarm without reloading; cards, path, charts | passed |
| T06 | Stopping the logger; file formats | `end_utc` written, the 14 fields of `run.json`, the columns and formats of `frames.csv` | passed |
| T07 | End-to-end values | frame bytes, `frames.csv`, `serial.log` and viewer give the same values | passed |
| T08 | Quick airtime check | difference of the 60-byte and 20-byte airtime 54.6–58.0 ms (±3 %, #21) | passed: 56.60 and 56.61 ms |
| T09 | Node reset and power loss | counters 0, 1, 2, 0, 1, 0; viewer: restarts 2, lost 0 | passed |
| T10 | Frame sent while the gateway is in reset | that frame is missing; viewer: lost 1, restarts 0 | passed |
| T11 | Gateway USB pulled during a run | logger ends with a clear message and exit code ≠ 0, `end_utc` written, frames kept | passed |
| T12 | Logger stopped and restarted | earlier runs untouched; two runs in one minute get `_01` and `_02` | passed |
| T13 | Valid, invalid and broken lines | 23 lines kept unchanged, exactly 11 rows with the right `reject_reason` | passed |
| T14 | Existing run kept | logger refuses an existing run ID; files byte for byte unchanged | passed |
| T15 | 75 minutes, unchanged firmware | heartbeats at minutes 0 and 60, every alarm on time, no needless alarm, no loss | passed: 42 of 42 frames, heartbeat at 59.99 min |
| T16 | Silent node | a node unheard for more than 65 min is shown as `Silent` | passed |
| T17 | Firmware version warnings | one warning for `-dirty`, `unknown` or a differing version | passed |
| T18 | Wrong settings and options | invalid values are refused and create no run | passed |
| T19 | Replay of the demo run | replay at 10× and 60×; files unchanged | passed |
| T20 | Alarm thresholds at the limits | 55.00 / 55.01 °C, 20.00 / 19.99 %RH, 20000 / 19999 Ω, values not available | passed |
| T21 | Out of range and back | frames resume by themselves after the link is lost by distance | not done: left to M4; recovery after lost frames is covered by T10 |
| T22 | Two nodes at once | frames of both nodes kept apart, counters per node, no loss | passed: 19 + 19 frames |
| T23 | Two nodes started at once (collision) | colliding frames may be lost, but no wrong data is recorded | passed: 3–4 frames lost, all 14 rows valid |
| T24 | Alarm and heartbeat due together; dry air | alarm first, then heartbeat; low humidity alone gives no alarm; viewer amber | passed (node logic on the laptop, viewer with the fake gateway) |

T08 used the measuring firmware of #21 (branch `m1/airtime-check`, commit `799dfdb`), because the normal firmware does
not time a transmission; `firmware/` is the same in its parent commit and in `f0ce83f`. Its output is in
[`t08/`](t08/): the line `# result` gives the two means and their difference. T20 and T24 called the threshold and
node-loop functions of `firmware/lib/` on the laptop with [`node_checker.sh`](node_checker.sh). T13, T14, T16–T18 and
T24 used the fake gateway instead of a board.

## Findings

None of them stopped M1. Fixed in the documentation together with this test: activating `.venv` before `python`, `pip`
and `streamlit`; `--server.address localhost` for the viewer, which otherwise is served to the whole local network; the
8-byte frame header in the README.

| Finding | Where it goes |
|---|---|
| The firmware version of a node is recorded nowhere; only the gateway's version reaches `run.json`, so a node with old or `-dirty` firmware would not be noticed | decision in M2 |
| A node does not report the end of an alarm; the viewer stays red until the next frame, up to an hour | decision in M2 |
| A single lost heartbeat makes a working, quiet node `Silent` for up to 55 minutes (hourly heartbeat, 65-minute limit) | decision in M2 |
| The status banner says "All nodes normal" while a node is `Silent` | viewer (#47) |
| An open viewer page does not list runs started after it was opened; reloading the page shows them | viewer (#47) |
| "Network path" shows only the routes of `topology` in the run metadata, so a second node is missing there | viewer (#47) |
| Streamlit warns that `use_container_width` is deprecated | viewer (#47) |
| `setup.sh` takes the newest Python it finds (3.15 on the test laptop), while the project targets 3.12 | to be decided |
| `frame-format.md` says an alarm flag is set when a reading "exceeds" its threshold; for humidity and gas it is set below the threshold | contract wording, decision pull request |
| `firmware/README.md` says the receiver rejects frames with alarm flag bits 3–7 or hop count 0; `data-model.md` has no `reject_reason` for them | contract wording, decision pull request |
| Two boards drifted apart by about 35 ms per minute (T23), so frames sent at the same time stop colliding after a few minutes | input for the clock drift measurement of M2 |

## This folder

| Path | Content |
|---|---|
| [`fake_gateway.py`](fake_gateway.py) | opens a virtual serial port and sends the lines of a script file to the logger, byte for byte; the file format is at the top of the script (macOS and Linux, Python standard library) |
| [`lines/`](lines/) | the script files of T13, T14 and T18, T16, T17 and T24 |
| [`node_checker.sh`](node_checker.sh), [`node_checker.c`](node_checker.c) | T20 and T24: builds the threshold and node-loop functions of a clone on the laptop (C11 compiler), calls them with the readings of the plan and compares the result with it; exit code 0 if every row passes |
| [`t08/`](t08/) | serial output of the two T08 measurements (board 4, `799dfdb`) |
| [`runs/`](runs/) | the run folders written by the logger during the test, unchanged; they are test evidence, not measurements |

Example (T13), in two terminals from the repository root with `.venv` activated:

```bash
python3 tests/acceptance/m1/fake_gateway.py tests/acceptance/m1/lines/t13.txt   # prints export GW=/dev/ttys…
PYTHONPATH=gateway-logger python -m gateway_logger --port "$GW" --site lab --out /tmp/m1-runs
```

Stop the logger with Ctrl+C before the fake gateway; the other way round, the logger sees a lost serial port.

T20 and T24: `bash tests/acceptance/m1/node_checker.sh .`
