# Status

_Last updated: 12.12.2026. Update this file at every supervisor meeting._

## Now

- **Active milestone:** M1 single link and logger, target 11.12.2026 (set for the supervisor meeting on 27.11.2026):
  done, all its cards are closed and its acceptance test passed; to be merged into `main` as `m1-single-link`. Next: M2.
- **Done so far:** preliminary model and poster; project proposal; midterm report; TÜBİTAK 2209-A application;
  hardware ordered, delivered and soldered; development plan (single link → multi-hop network → security layer);
  first flash (#17): the clone ST-LINK/V2 works with the STM32WLE5, the read protection of the factory firmware is
  removed on all four boards, and the procedure is in [`firmware/README.md`](../firmware/README.md#flashing).
- **M1:** toolchain (#16); a node sends heartbeats and alarms from a simulated sensor source to the gateway over the
  radio with the settings of D13 (#18, #22), the gateway writes every frame to USB (#19), and the logger records it
  (#20); the first run with real boards is
  [`data/runs/20261211T1201Z_lab_01`](../data/runs/20261211T1201Z_lab_01/) (10 of 10 frames). Quick airtime check
  (#21): the measured difference between the 60-byte and the 20-byte frame is 56.58 ms, the calculated one 56.32 ms
  (+0.46 %, accepted ±3 %). Run viewer (#24). Acceptance test of M1 on 11.12.2026: 23 of 24 tests passed, one left to
  M4 ([`tests/acceptance/m1/`](../tests/acceptance/m1/)).
- **Next supervisor meeting:** not set yet (the last one was on 27.11.2026).

## Hardware

| In hand | Missing |
|---|---|
| 4 × Seeed Wio-E5 mini (STM32WLE5JC) | temperature/humidity sensor |
| 1 × ST-LINK/V2 programmer (clone) | gas/VOC sensor |
| | power profiler (fallback: shunt resistor + oscilloscope) |

The boards are numbered 1–4 (numbers given on 11.12.2026; write them on the boards). A board is identified by the USB
serial number of its CP2102N (macOS: `ioreg -p IOUSB -l`; Linux: `udevadm info`). First flashed on 09.12.2026 with the
ST-LINK/V2 clone (ST-LINK firmware V2J29S7) and STM32CubeProgrammer 2.24.0; all four had the factory AT firmware
4.0.11 and RDP `0xBB` (level 1) without WRP, PCROP or ESE, and have RDP `0xAA` now.

| Board | CP2102N serial | Firmware (12.12.2026) |
|---|---|---|
| 1 | `f4e0143921c0ef1192cd6104cce47fdf` | node 2, `f0ce83f` |
| 2 | `0ca3287a24c0ef118f7c5d04cce47fdf` | not checked since the bench check of #45 on 09.12.2026 |
| 3 | `f265062421c0ef11b25f5d04cce47fdf` | gateway, `f0ce83f` |
| 4 | `0213e9c61fc0ef1186816504cce47fdf` | node 1, `f0ce83f` |

The factory AT firmware is erased on all boards and cannot be restored. Every flash needs an ST-LINK; with one ST-LINK
the boards are flashed one after the other ([`firmware/README.md`](../firmware/README.md#flashing)).

The missing parts are not planned for the near term. Milestones M1–M4 need only the hardware in hand; M5 waits for
the sensors and a way to measure current ([MILESTONES.md](MILESTONES.md)).

## Open points

- Findings of the M1 acceptance test to decide in M2
  ([`tests/acceptance/m1/`](../tests/acceptance/m1/README.md#findings)): the firmware version of a node is not recorded
  anywhere, and a node does not report the end of an alarm.
- One ST-LINK/V2 for the whole team: every flash needs it, since the boards cannot be flashed over USB. A second one
  would let the node and gateway work go on in parallel; to be decided.
- TÜBİTAK 2209-A: decision pending (as of 30.10.2026).
- Forest measurements (stage B): permit request to be prepared through the supervisor.
- Measurement method and safety rules for the small, controlled gas/smoke source: to be defined with the supervisor.
