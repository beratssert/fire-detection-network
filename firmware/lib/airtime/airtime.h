#ifndef AIRTIME_H
#define AIRTIME_H

#include <stdbool.h>
#include <stdint.h>

/*
 * Hardware-independent LoRa time-on-air calculation (C11, integer arithmetic only, no HAL).
 *
 * Formula (Semtech AN1200.13 / SX126x datasheet, matching poster/lora.py):
 *   Ts     = 2^SF / BW                                   [s]
 *   T_pre  = (preamble_symbols + 4.25) * Ts              [s]
 *   N_pay  = 8 + max(ceil((8 * PL - 4 * SF + 28 + 16 * CRC - 20 * IH) /
 *                         (4 * (SF - 2 * DE))) * (CR + 4), 0)   [symbols]
 *   ToA    = T_pre + N_pay * Ts                          [s]
 *
 * where:
 *   PL   = payload length in bytes (0..255)
 *   SF   = spreading factor (7..12)
 *   BW   = channel bandwidth in Hz (125000, 250000 or 500000)
 *   CR   = coding rate index (1..4 for 4/5..4/8)
 *   CRC  = 1 if CRC is enabled, 0 otherwise
 *   IH   = 1 for implicit header, 0 for explicit header
 *   DE   = 1 if low data rate optimisation (LDRO) is enabled, 0 otherwise
 *
 * Evaluated in quarter symbols:
 *   quarter_symbols = 4 * preamble_symbols + 17 + 4 * N_pay
 *   ToA_us          = quarter_symbols * 2^SF * 1000000 / (4 * BW)
 * For 125 kHz, 250 kHz and 500 kHz with SF 7..12, the result in microseconds is exact.
 */

typedef struct {
    uint8_t sf;                /* spreading factor 7..12 */
    uint32_t bandwidth_hz;     /* channel bandwidth in Hz: 125000, 250000 or 500000 */
    uint8_t coding_rate;       /* coding rate 1..4 for 4/5..4/8 */
    uint16_t preamble_symbols; /* programmed preamble length in symbols, e.g. 8 */
    bool explicit_header;      /* true for explicit header (IH = 0), false for implicit (IH = 1) */
    bool crc_on;               /* true if payload CRC is enabled (CRC = 1) */
    bool ldro;                 /* true if low data rate optimisation is enabled (DE = 1) */
    uint32_t frequency_hz;     /* RF carrier frequency in Hz, e.g. 868100000 */
    uint8_t sync_word;         /* LoRa sync word byte: 0x12 private network, 0x34 public LoRaWAN */
    int8_t tx_power_dbm;       /* transmit power in dBm (-9..22 on high-power PA) */
} lora_params_t;

/*
 * Returns the default radio parameters decided in D13 (firmware/README.md, Radio settings):
 * 868.1 MHz, SF7, 125 kHz, CR 4/5, 8-symbol preamble, explicit header, CRC on,
 * ldro = airtime_ldro_needed(7, 125000), private sync word 0x12 and 14 dBm transmit power.
 */
lora_params_t lora_params_d13(void);

/*
 * Returns true if low data rate optimisation (LDRO) is recommended for the given spreading factor
 * (7..12) and bandwidth in Hz (125000, 250000 or 500000): symbol time 2^SF / BW >= 16.384 ms
 * (Semtech SX126x recommendation: SF11 and SF12 at 125 kHz, SF12 at 250 kHz).
 * Returns false for unsupported spreading factors or bandwidths.
 */
bool airtime_ldro_needed(uint8_t sf, uint32_t bandwidth_hz);

/*
 * Computes the LoRa time on air in microseconds for the given modulation parameters and payload
 * length in bytes (0..255). Ignores frequency_hz, sync_word and tx_power_dbm. Returns 0 if p is
 * NULL, sf is outside 7..12, bandwidth_hz is not 125000, 250000 or 500000, or coding_rate is
 * outside 1..4.
 */
uint32_t airtime_us(const lora_params_t *p, uint8_t payload_len);

#endif /* AIRTIME_H */
