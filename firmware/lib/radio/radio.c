#include "radio/radio.h"

#include <stdbool.h>

#define RADIO_FREQ_MIN_HZ   150000000U
#define RADIO_FREQ_MAX_HZ   960000000U
#define RADIO_XTAL_FREQ_HZ  32000000ULL
#define RADIO_TX_POWER_MIN  (-9)
#define RADIO_TX_POWER_MAX  22

#define RADIO_PACKET_TYPE_LORA 0x01U
#define RADIO_RAMP_40_US       0x02U
#define RADIO_BW_125_KHZ       0x04U
#define RADIO_BW_250_KHZ       0x05U
#define RADIO_BW_500_KHZ       0x06U
#define RADIO_HEADER_EXPLICIT  0x00U
#define RADIO_HEADER_IMPLICIT  0x01U
#define RADIO_CRC_OFF          0x00U
#define RADIO_CRC_ON           0x01U
#define RADIO_IQ_NORMAL        0x00U

/* Register addresses (MSB, LSB) and values from ST's STM32CubeWL driver. */
#define RADIO_REG_OCP_MSB       0x08U
#define RADIO_REG_OCP_LSB       0xE7U
#define RADIO_OCP_HP_PA         0x38U
#define RADIO_REG_SYNC_WORD_MSB 0x07U
#define RADIO_REG_SYNC_WORD_LSB 0x40U

/* IRQ mask: TxDone (0x0001) | RxDone (0x0002) | HeaderErr (0x0020) | CrcErr (0x0040) | Timeout (0x0200). */
#define RADIO_IRQ_MASK_MSB 0x02U
#define RADIO_IRQ_MASK_LSB 0x63U

static bool is_valid_sf(uint8_t sf)
{
    return (sf >= 7U) && (sf <= 12U);
}

static bool is_valid_coding_rate(uint8_t coding_rate)
{
    return (coding_rate >= 1U) && (coding_rate <= 4U);
}

static bool bandwidth_code(uint32_t bandwidth_hz, uint8_t *code_out)
{
    switch (bandwidth_hz) {
    case 125000U:
        *code_out = RADIO_BW_125_KHZ;
        return true;
    case 250000U:
        *code_out = RADIO_BW_250_KHZ;
        return true;
    case 500000U:
        *code_out = RADIO_BW_500_KHZ;
        return true;
    default:
        return false;
    }
}

static bool calibrate_image_band(uint32_t frequency_hz, uint8_t band_out[2])
{
    if (frequency_hz > 900000000U) {
        band_out[0] = 0xE1U;
        band_out[1] = 0xE9U;
        return true;
    }
    if (frequency_hz > 850000000U) {
        band_out[0] = 0xD7U;
        band_out[1] = 0xDBU;
        return true;
    }
    if (frequency_hz > 770000000U) {
        band_out[0] = 0xC1U;
        band_out[1] = 0xC5U;
        return true;
    }
    if (frequency_hz > 460000000U) {
        band_out[0] = 0x75U;
        band_out[1] = 0x81U;
        return true;
    }
    if (frequency_hz > 425000000U) {
        band_out[0] = 0x6BU;
        band_out[1] = 0x6FU;
        return true;
    }
    return false;
}

void radio_sync_word_registers(uint8_t sync_word, uint8_t out[2])
{
    if (out == NULL) {
        return;
    }
    out[0] = (uint8_t)((sync_word & 0xF0U) | 0x04U);
    out[1] = (uint8_t)(((sync_word & 0x0FU) << 4) | 0x04U);
}

void radio_frequency_word(uint32_t frequency_hz, uint8_t out[4])
{
    if (out == NULL) {
        return;
    }
    uint32_t word = (uint32_t)(((uint64_t)frequency_hz << 25) / RADIO_XTAL_FREQ_HZ);
    out[0] = (uint8_t)(word >> 24);
    out[1] = (uint8_t)(word >> 16);
    out[2] = (uint8_t)(word >> 8);
    out[3] = (uint8_t)(word);
}

int16_t radio_rssi_half_db(uint8_t rssi_pkt)
{
    return (int16_t)(-(int16_t)rssi_pkt);
}

int8_t radio_snr_quarter_db(uint8_t snr_pkt)
{
    if (snr_pkt >= 128U) {
        return (int8_t)((int)snr_pkt - 256);
    }
    return (int8_t)snr_pkt;
}

size_t radio_config_commands(const lora_params_t *p, uint8_t payload_len, radio_cmd_t *cmds, size_t max_cmds)
{
    uint8_t bw_code = 0U;
    uint8_t cal_band[2] = {0U, 0U};

    if ((p == NULL) || (cmds == NULL) || (max_cmds < RADIO_CONFIG_COMMANDS)) {
        return 0U;
    }
    if (!is_valid_sf(p->sf) || !is_valid_coding_rate(p->coding_rate) || !bandwidth_code(p->bandwidth_hz, &bw_code)) {
        return 0U;
    }
    if ((p->frequency_hz < RADIO_FREQ_MIN_HZ) || (p->frequency_hz > RADIO_FREQ_MAX_HZ) ||
        !calibrate_image_band(p->frequency_hz, cal_band)) {
        return 0U;
    }
    if ((p->tx_power_dbm < RADIO_TX_POWER_MIN) || (p->tx_power_dbm > RADIO_TX_POWER_MAX)) {
        return 0U;
    }

    uint8_t freq_word[4];
    radio_frequency_word(p->frequency_hz, freq_word);

    uint8_t sync_regs[2];
    radio_sync_word_registers(p->sync_word, sync_regs);

    cmds[0] = (radio_cmd_t){
        .opcode = RADIO_CMD_CALIBRATE_IMAGE,
        .len = 2U,
        .params = {cal_band[0], cal_band[1]}
    };
    cmds[1] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_PACKET_TYPE,
        .len = 1U,
        .params = {RADIO_PACKET_TYPE_LORA}
    };
    cmds[2] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_RF_FREQUENCY,
        .len = 4U,
        .params = {freq_word[0], freq_word[1], freq_word[2], freq_word[3]}
    };
    cmds[3] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_PA_CONFIG,
        .len = 4U,
        .params = {0x04U, 0x07U, 0x00U, 0x01U}
    };
    cmds[4] = (radio_cmd_t){
        .opcode = RADIO_CMD_WRITE_REGISTER,
        .len = 3U,
        .params = {RADIO_REG_OCP_MSB, RADIO_REG_OCP_LSB, RADIO_OCP_HP_PA}
    };
    cmds[5] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_TX_PARAMS,
        .len = 2U,
        .params = {(uint8_t)p->tx_power_dbm, RADIO_RAMP_40_US}
    };
    cmds[6] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_BUFFER_BASE_ADDRESS,
        .len = 2U,
        .params = {0x00U, 0x00U}
    };
    cmds[7] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_MODULATION_PARAMS,
        .len = 4U,
        .params = {p->sf, bw_code, p->coding_rate, p->ldro ? 0x01U : 0x00U}
    };
    cmds[8] = (radio_cmd_t){
        .opcode = RADIO_CMD_SET_PACKET_PARAMS,
        .len = 6U,
        .params = {
            (uint8_t)(p->preamble_symbols >> 8),
            (uint8_t)(p->preamble_symbols & 0xFFU),
            p->explicit_header ? RADIO_HEADER_EXPLICIT : RADIO_HEADER_IMPLICIT,
            payload_len,
            p->crc_on ? RADIO_CRC_ON : RADIO_CRC_OFF,
            RADIO_IQ_NORMAL
        }
    };
    cmds[9] = (radio_cmd_t){
        .opcode = RADIO_CMD_WRITE_REGISTER,
        .len = 4U,
        .params = {RADIO_REG_SYNC_WORD_MSB, RADIO_REG_SYNC_WORD_LSB, sync_regs[0], sync_regs[1]}
    };
    cmds[10] = (radio_cmd_t){
        .opcode = RADIO_CMD_CFG_DIO_IRQ,
        .len = 8U,
        .params = {
            RADIO_IRQ_MASK_MSB, RADIO_IRQ_MASK_LSB,
            RADIO_IRQ_MASK_MSB, RADIO_IRQ_MASK_LSB,
            0x00U, 0x00U, 0x00U, 0x00U
        }
    };

    return RADIO_CONFIG_COMMANDS;
}
