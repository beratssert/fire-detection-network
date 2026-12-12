#include "airtime/airtime.h"

#include <stddef.h>

static bool is_valid_sf(uint8_t sf)
{
    return (sf >= 7U) && (sf <= 12U);
}

static bool is_valid_bandwidth(uint32_t bandwidth_hz)
{
    return (bandwidth_hz == 125000U) || (bandwidth_hz == 250000U) || (bandwidth_hz == 500000U);
}

static bool is_valid_coding_rate(uint8_t coding_rate)
{
    return (coding_rate >= 1U) && (coding_rate <= 4U);
}

lora_params_t lora_params_d13(void)
{
    lora_params_t p = {
        .sf = 7U,
        .bandwidth_hz = 125000U,
        .coding_rate = 1U,
        .preamble_symbols = 8U,
        .explicit_header = true,
        .crc_on = true,
        .ldro = airtime_ldro_needed(7U, 125000U),
        .frequency_hz = 868100000U,
        .sync_word = 0x12U,
        .tx_power_dbm = 14
    };
    return p;
}

bool airtime_ldro_needed(uint8_t sf, uint32_t bandwidth_hz)
{
    /* Symbol time Ts = 2^SF / BW >= 16.384 ms = 16384 / 1000000 s. */
    return is_valid_sf(sf) && is_valid_bandwidth(bandwidth_hz) &&
           (((1ULL << sf) * 1000000ULL) >= (16384ULL * (uint64_t)bandwidth_hz));
}

uint32_t airtime_us(const lora_params_t *p, uint8_t payload_len)
{
    if ((p == NULL) || !is_valid_sf(p->sf) || !is_valid_bandwidth(p->bandwidth_hz) ||
        !is_valid_coding_rate(p->coding_rate)) {
        return 0U;
    }

    int32_t crc = p->crc_on ? 1 : 0;
    int32_t ih = p->explicit_header ? 0 : 1;
    int32_t de = p->ldro ? 1 : 0;

    int32_t num = (8 * (int32_t)payload_len) - (4 * (int32_t)p->sf) + 28 + (16 * crc) - (20 * ih);
    int32_t den = 4 * ((int32_t)p->sf - (2 * de));

    uint32_t payload_symbols = 8U;
    if (num > 0) {
        uint32_t blocks = (uint32_t)((num + den - 1) / den);
        payload_symbols += blocks * ((uint32_t)p->coding_rate + 4U);
    }

    uint64_t quarter_symbols = (4ULL * (uint64_t)p->preamble_symbols) + 17ULL + (4ULL * (uint64_t)payload_symbols);
    uint64_t numerator = quarter_symbols * (1ULL << p->sf) * 1000000ULL;
    uint64_t denominator = 4ULL * (uint64_t)p->bandwidth_hz;

    return (uint32_t)(numerator / denominator);
}
