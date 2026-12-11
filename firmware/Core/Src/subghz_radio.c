#include "subghz_radio.h"

#include <stddef.h>

#include "main.h"
#include "radio/radio.h"

/* Commands that lib/radio leaves to the board (opcodes of the STM32WLE5 reference manual RM0461). */
#define CMD_SET_STANDBY        0x80U
#define CMD_SET_RX             0x82U
#define CMD_SET_TX             0x83U
#define CMD_CALIBRATE          0x89U
#define CMD_SET_REGULATOR_MODE 0x96U
#define CMD_SET_TCXO_MODE      0x97U
#define CMD_CLR_IRQ_STATUS     0x02U
#define CMD_GET_IRQ_STATUS     0x12U
#define CMD_GET_RX_BUFFER_STAT 0x13U
#define CMD_GET_PACKET_STATUS  0x14U

#define STANDBY_RC         0x00U
#define REGULATOR_SMPS     0x01U
#define CALIBRATE_ALL      0x7FU
#define TCXO_1_7V          0x01U
/* TCXO start-up time in steps of 15.625 us: 640 = 10 ms, as RF_WAKEUP_TIME of ST's driver. */
#define TCXO_TIMEOUT_STEPS 640U

/* Registers and values of ST's driver (radio_driver.c / radio_driver.h). */
#define REG_XTA_TRIM       0x0911U
#define REG_DRV_CTRL       0x091FU
#define DRV_CTRL_3_3V      0x0EU /* workaround: trim the power LDO to 3.3 V */
#define REG_TX_CLAMP       0x08D8U
#define TX_CLAMP_HP_BITS   0x1EU /* erratum: better resistance of RFO_HP to antenna mismatch */

#define IRQ_TX_DONE        0x0001U
#define IRQ_RX_DONE        0x0002U
#define IRQ_HEADER_ERR     0x0020U
#define IRQ_CRC_ERR        0x0040U
#define IRQ_TIMEOUT        0x0200U

static bool set_cmd(SUBGHZ_HandleTypeDef *h, uint8_t opcode, const uint8_t *params, uint16_t len)
{
    uint8_t buf[RADIO_CMD_PARAMS_MAX];
    if (len > sizeof buf) {
        return false;
    }
    for (uint16_t i = 0U; i < len; i++) {
        buf[i] = params[i];
    }
    return HAL_SUBGHZ_ExecSetCmd(h, (SUBGHZ_RadioSetCmd_t)opcode, buf, len) == HAL_OK;
}

static bool write_reg(SUBGHZ_HandleTypeDef *h, uint16_t addr, uint8_t value)
{
    return HAL_SUBGHZ_WriteRegister(h, addr, value) == HAL_OK;
}

/*
 * Reads the IRQ status into *irq_status. Returns false if the command failed: after a time-out the HAL keeps
 * ErrorCode set until HAL_SUBGHZ_Init(), so every later command fails too and the radio no longer answers.
 */
static bool get_irq_status(SUBGHZ_HandleTypeDef *h, uint16_t *irq_status)
{
    uint8_t irq[2] = {0U, 0U};
    if (HAL_SUBGHZ_ExecGetCmd(h, (SUBGHZ_RadioGetCmd_t)CMD_GET_IRQ_STATUS, irq, 2U) != HAL_OK) {
        return false;
    }
    *irq_status = (uint16_t)(((uint16_t)irq[0] << 8) | irq[1]);
    return true;
}

static bool clear_irq_status(SUBGHZ_HandleTypeDef *h)
{
    static const uint8_t all[2] = {0xFFU, 0xFFU};
    return set_cmd(h, CMD_CLR_IRQ_STATUS, all, 2U);
}

/* RF switch of the Wio-E5: off = both low, TX on the high-power PA = PA4 low and PA5 high. */
static void rf_switch_off(void)
{
    HAL_GPIO_WritePin(RF_CTRL1_GPIO_Port, RF_CTRL1_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(RF_CTRL2_GPIO_Port, RF_CTRL2_Pin, GPIO_PIN_RESET);
}

static void rf_switch_rx(void)
{
    HAL_GPIO_WritePin(RF_CTRL2_GPIO_Port, RF_CTRL2_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(RF_CTRL1_GPIO_Port, RF_CTRL1_Pin, GPIO_PIN_SET);
}

static void rf_switch_tx(void)
{
    HAL_GPIO_WritePin(RF_CTRL1_GPIO_Port, RF_CTRL1_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(RF_CTRL2_GPIO_Port, RF_CTRL2_Pin, GPIO_PIN_SET);
}

subghz_radio_status_t subghz_radio_init(SUBGHZ_HandleTypeDef *hsubghz, const lora_params_t *p, uint8_t payload_len)
{
    static const uint8_t standby[1] = {STANDBY_RC};
    static const uint8_t smps[1] = {REGULATOR_SMPS};
    static const uint8_t tcxo[4] = {TCXO_1_7V, (uint8_t)(TCXO_TIMEOUT_STEPS >> 16), (uint8_t)(TCXO_TIMEOUT_STEPS >> 8),
                                    (uint8_t)TCXO_TIMEOUT_STEPS};
    static const uint8_t calibrate[1] = {CALIBRATE_ALL};
    radio_cmd_t cmds[RADIO_CONFIG_COMMANDS];

    if (hsubghz == NULL || p == NULL ||
        radio_config_commands(p, payload_len, cmds, RADIO_CONFIG_COMMANDS) != RADIO_CONFIG_COMMANDS) {
        return SUBGHZ_RADIO_ERROR;
    }
    rf_switch_off();

    /* Board set-up, in the order of SUBGRF_Init(). */
    bool ok = set_cmd(hsubghz, CMD_SET_STANDBY, standby, 1U) && set_cmd(hsubghz, CMD_SET_REGULATOR_MODE, smps, 1U) &&
              set_cmd(hsubghz, CMD_SET_TCXO_MODE, tcxo, 4U) && write_reg(hsubghz, REG_XTA_TRIM, 0x00U) &&
              set_cmd(hsubghz, CMD_CALIBRATE, calibrate, 1U) && write_reg(hsubghz, REG_DRV_CTRL, DRV_CTRL_3_3V);

    /* TX clamp workaround of SUBGRF_SetTxParams() for the high-power PA. */
    uint8_t clamp = 0U;
    ok = ok && HAL_SUBGHZ_ReadRegister(hsubghz, REG_TX_CLAMP, &clamp) == HAL_OK &&
         write_reg(hsubghz, REG_TX_CLAMP, (uint8_t)(clamp | TX_CLAMP_HP_BITS));

    /* LoRa settings of D13 from lib/radio. */
    for (size_t i = 0U; ok && i < RADIO_CONFIG_COMMANDS; i++) {
        ok = set_cmd(hsubghz, cmds[i].opcode, cmds[i].params, cmds[i].len);
    }
    ok = ok && clear_irq_status(hsubghz);
    return ok ? SUBGHZ_RADIO_OK : SUBGHZ_RADIO_ERROR;
}

uint32_t subghz_radio_tx_cycles = 0U;

subghz_radio_status_t subghz_radio_transmit(SUBGHZ_HandleTypeDef *hsubghz, const uint8_t *buf, uint8_t len,
                                            uint32_t timeout_ms, uint16_t *irq_status)
{
    static const uint8_t standby[1] = {STANDBY_RC};
    static const uint8_t no_radio_timeout[3] = {0x00U, 0x00U, 0x00U}; /* the time limit is kept here instead */
    uint8_t payload[UINT8_MAX];
    uint16_t irq = 0U;

    if (hsubghz == NULL || buf == NULL || len == 0U) {
        return SUBGHZ_RADIO_ERROR;
    }
    for (uint8_t i = 0U; i < len; i++) {
        payload[i] = buf[i];
    }
    if (!clear_irq_status(hsubghz) || HAL_SUBGHZ_WriteBuffer(hsubghz, 0x00U, payload, len) != HAL_OK) {
        return SUBGHZ_RADIO_ERROR;
    }

    rf_switch_tx();
    subghz_radio_status_t status = SUBGHZ_RADIO_TIMEOUT;
    uint32_t start_cycles = DWT->CYCCNT;
    if (!set_cmd(hsubghz, CMD_SET_TX, no_radio_timeout, 3U)) {
        status = SUBGHZ_RADIO_ERROR;
    } else {
        uint32_t start = HAL_GetTick();
        while ((HAL_GetTick() - start) < timeout_ms) {
            if (!get_irq_status(hsubghz, &irq)) {
                status = SUBGHZ_RADIO_ERROR;
                break;
            }
            if ((irq & (IRQ_TX_DONE | IRQ_TIMEOUT)) != 0U) {
                subghz_radio_tx_cycles = DWT->CYCCNT - start_cycles;
                status = ((irq & IRQ_TX_DONE) != 0U) ? SUBGHZ_RADIO_OK : SUBGHZ_RADIO_TIMEOUT;
                break;
            }
        }
    }
    /* Standby first, so that the PA is off before the RF switch opens, also after a time-out during TX. */
    (void)set_cmd(hsubghz, CMD_SET_STANDBY, standby, 1U);
    rf_switch_off();
    (void)clear_irq_status(hsubghz);
    if (irq_status != NULL) {
        *irq_status = irq;
    }
    return status;
}

subghz_radio_status_t subghz_radio_start_rx(SUBGHZ_HandleTypeDef *hsubghz)
{
    static const uint8_t continuous[3] = {0xFFU, 0xFFU, 0xFFU}; /* RX timeout 0xFFFFFF: stay in RX */
    if (hsubghz == NULL || !clear_irq_status(hsubghz)) {
        return SUBGHZ_RADIO_ERROR;
    }
    rf_switch_rx();
    return set_cmd(hsubghz, CMD_SET_RX, continuous, 3U) ? SUBGHZ_RADIO_OK : SUBGHZ_RADIO_ERROR;
}

subghz_rx_result_t subghz_radio_poll_rx(SUBGHZ_HandleTypeDef *hsubghz, uint8_t *buf, uint8_t buf_size, uint8_t *len,
                                        uint8_t *rssi_pkt, uint8_t *snr_pkt)
{
    if (hsubghz == NULL || buf == NULL || len == NULL || rssi_pkt == NULL || snr_pkt == NULL) {
        return SUBGHZ_RX_ERROR;
    }
    uint16_t irq = 0U;
    if (!get_irq_status(hsubghz, &irq)) {
        return SUBGHZ_RX_ERROR;
    }
    if ((irq & (IRQ_RX_DONE | IRQ_HEADER_ERR)) == 0U) {
        return SUBGHZ_RX_NONE;
    }
    if (!clear_irq_status(hsubghz)) {
        return SUBGHZ_RX_ERROR;
    }
    if ((irq & IRQ_RX_DONE) == 0U) {
        return SUBGHZ_RX_NONE; /* header error: nothing usable, RSSI of the frame is not known */
    }

    uint8_t status[3] = {0U, 0U, 0U};
    if (HAL_SUBGHZ_ExecGetCmd(hsubghz, (SUBGHZ_RadioGetCmd_t)CMD_GET_PACKET_STATUS, status, 3U) != HAL_OK) {
        return SUBGHZ_RX_ERROR;
    }
    *rssi_pkt = status[0];
    *snr_pkt = status[1];
    if ((irq & IRQ_CRC_ERR) != 0U) {
        return SUBGHZ_RX_CRC_ERROR;
    }

    uint8_t rx_buffer_status[2] = {0U, 0U}; /* payload length, start address in the data buffer */
    if (HAL_SUBGHZ_ExecGetCmd(hsubghz, (SUBGHZ_RadioGetCmd_t)CMD_GET_RX_BUFFER_STAT, rx_buffer_status, 2U) !=
        HAL_OK) {
        return SUBGHZ_RX_ERROR;
    }
    uint8_t n = (rx_buffer_status[0] < buf_size) ? rx_buffer_status[0] : buf_size;
    if (n > 0U && HAL_SUBGHZ_ReadBuffer(hsubghz, rx_buffer_status[1], buf, n) != HAL_OK) {
        return SUBGHZ_RX_ERROR;
    }
    *len = n;
    return SUBGHZ_RX_FRAME;
}
