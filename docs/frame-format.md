# Frame format

Interface contract between the firmware and the logger. All multi-byte fields are **little endian** (D4).

| Offset | Field | Size | Type | Notes |
|---|---|---|---|---|
| 0 | node ID | 2 B | u16 | identifies the source node |
| 2 | hop count | 1 B | u8 | the source writes 1; every relay adds 1 before it forwards the frame, so the gateway sees the number of radio hops. A relay does not forward a frame whose hop count is already 255 |
| 3 | epoch (low byte) | 1 B | u8 | the receiver rebuilds the full epoch |
| 4 | counter | 4 B | u32 | increases with every frame of a node |
| 8 | data | 12 B | | message type and readings, see [Data field](#data-field) |
| 20 | authentication tag | 8 B | | AES-256-CCM, added in M3 |

A frame has **28 bytes** with the tag (from M3) and **20 bytes** without it (M1, M2). Relays change the hop count, so it
cannot be covered by the authentication tag.

## Data field

Offsets within the data field:

| Offset | Field | Size | Type | Unit | Not available |
|---|---|---|---|---|---|
| 0 | message type | 1 B | u8 | 1 = heartbeat (hourly), 2 = alarm | — |
| 1 | alarm flags | 1 B | u8 | bit 0 temperature, bit 1 humidity, bit 2 gas | — |
| 2 | temperature | 2 B | i16 | 0.01 °C | −32768 |
| 4 | humidity | 2 B | u16 | 0.01 %RH | 65535 |
| 6 | gas resistance | 4 B | u32 | Ω | 4294967295 |
| 10 | battery voltage | 2 B | u16 | mV | 65535 |

- **Message types:** 0 and 3–255 are reserved. A new type is added through a decision pull request. The receiver
  rejects a frame with an unknown type.
- **Alarm flags:** a bit is set when the reading in this frame exceeds its alarm threshold, in both message types.
  Bits 3–7 are 0. The thresholds are firmware configuration, not part of this contract.
- **Not available:** a value that was not measured (for example a sensor that is not fitted) is sent as the value in
  the last column.
- **Age of the readings:** temperature, humidity and battery voltage are measured for every frame. The gas resistance
  is measured only every `NODE_GAS_INTERVAL_S` (default 300 s, [firmware/README.md](../firmware/README.md#node-loop-m1));
  frames in between carry the last measured value, which is therefore up to that interval old, and its alarm flag is
  evaluated on that value (D15). The frame has no time stamp of its own; the logger records the receive time.
- **Restart (M1, M2):** the epoch is always 1 until the non-volatile epoch of M3 (see *Security fields*). After a
  restart the counter starts again at 0, so the same epoch and counter values appear again, and the node sends a
  heartbeat at once; so a node sends one heartbeat per hour plus one at every start-up (D15). A counter that falls back
  to 0 therefore marks a restart, not lost frames.

## Examples

Frames without the tag (M1), node 1, hop count 1, epoch 1:

| Frame | Hex |
|---|---|
| heartbeat, counter 5, 27.40 °C, 45.00 %RH, 100000 Ω, 3300 mV | `01000101050000000100b40a9411a0860100e40c` |
| alarm (gas flag), counter 6, 27.41 °C, 44.90 %RH, 12000 Ω, 3298 mV | `01000101060000000204b50a8a11e02e0000e20c` |

## Airtime

At SF7, 125 kHz bandwidth, coding rate 4/5, 8-symbol preamble, explicit header and CRC, the airtime of the 28-byte
frame is 66.8 ms; without the tag (20 B) it is 56.6 ms. Hypothesis 3 tests this on the hardware.

The preliminary model ([`poster/results/security.csv`](../poster/results/security.csv)) assumed 27 B and 19 B (66.8 ms
and 51.5 ms), before the hop count byte was added. The extra byte does not change the airtime of the frame with the
tag at SF7–SF10 and SF12; at SF11 it grows from 823.3 ms to 905.2 ms. Without the tag it grows from 51.5 ms to
56.6 ms at SF7.

## Security fields

- **Keys:** each node key is derived from a master key and the node ID. The master key stays on the laptop.
- **Cipher:** AES-256 in CCM mode with an 8-byte tag. If the hardware AES unit of the STM32WLE5 does not support CCM
  as needed, a software implementation is used and its cost is reported separately.
- **Nonce (9 B):** counter (4 B) ‖ epoch (3 B) ‖ node ID (2 B). The counter is kept in RAM; at every start-up the node
  writes epoch + 1 to non-volatile memory before its first frame, so a nonce should not repeat after a power loss.
- **Replay protection:** the gateway keeps the highest counter per node and epoch and rejects old or repeated counters.
- **Hop count (known limitation):** relays change the hop count, so it is not covered by the tag, and an attacker on
  the path can change it. Hop-by-hop authentication would cost at least 8 B per hop, extra keys and energy, so this is
  accepted as a trade-off. All other fields stay protected, so readings and alarms cannot be forged. Because the routes
  are fixed, the analysis compares the hop count with the value expected from `nodes.csv` and flags rows that differ.
  The M3 attack tests include changed hop counts.

## Open

These points are open decisions in [decisions.md](decisions.md) and are filled in here by the pull request that
decides them:

- bytes authenticated as associated data (D5); the hop count cannot be one of them;
- key derivation (D6) and the synchronisation beacon (D8);
- shared test vectors for encoding and authentication (D10).
