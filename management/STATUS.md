# Status

_Last updated: 09.12.2026. Update this file at every supervisor meeting._

## Now

- **Active milestone:** M1 single link and logger, target 11.12.2026 (set for the supervisor meeting on 27.11.2026).
- **Done so far:** preliminary model and poster; project proposal; midterm report; TÜBİTAK 2209-A application;
  hardware ordered, delivered and soldered; development plan (single link → multi-hop network → security layer);
  first flash (#17): the clone ST-LINK/V2 works with the STM32WLE5, the read protection of the factory firmware is
  removed on all four boards, and the procedure is in [`firmware/README.md`](../firmware/README.md#flashing).
- **Next supervisor meeting:** 27.11.2026.

## Hardware

| In hand | Missing |
|---|---|
| 4 × Seeed Wio-E5 mini (STM32WLE5JC) | temperature/humidity sensor |
| 1 × ST-LINK/V2 programmer (clone) | gas/VOC sensor |
| | power profiler (fallback: shunt resistor + oscilloscope) |

The boards are numbered 1–4 (written on each board). Flashed on 09.12.2026 with the ST-LINK/V2 clone (ST-LINK firmware
V2J29S7) and STM32CubeProgrammer 2.24.0:

| Board | Factory firmware | Option bytes before | Now |
|---|---|---|---|
| 1 | AT 4.0.11 | RDP `0xBB` (level 1), no WRP, PCROP or ESE | RDP `0xAA`; test firmware of #17 (PR #44), start line and LED checked |
| 2 | AT 4.0.11 | same | same |
| 3 | AT 4.0.11 | same | same |
| 4 | AT 4.0.11 | same | same |

The factory AT firmware is erased on all boards and cannot be restored. Every flash needs an ST-LINK; with one ST-LINK
the boards are flashed one after the other ([`firmware/README.md`](../firmware/README.md#flashing)).

The missing parts are not planned for the near term. Milestones M1–M4 need only the hardware in hand; M5 waits for
the sensors and a way to measure current ([MILESTONES.md](MILESTONES.md)).

## Open points

- One ST-LINK/V2 for the whole team: every flash needs it, since the boards cannot be flashed over USB. A second one
  would let the node and gateway work go on in parallel; to be decided.
- TÜBİTAK 2209-A: decision pending (as of 30.10.2026).
- Forest measurements (stage B): permit request to be prepared through the supervisor.
- Measurement method and safety rules for the small, controlled gas/smoke source: to be defined with the supervisor.
