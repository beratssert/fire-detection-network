#ifndef SUBGHZ_RADIO_H
#define SUBGHZ_RADIO_H

#include <stdbool.h>
#include <stdint.h>

#include "airtime/airtime.h"
#include "stm32wlxx_hal.h"

/*
 * Board layer of the sub-GHz radio on the Wio-E5 mini (STM32WLE5JC): sends the command bytes of lib/radio over the
 * internal SUBGHZ SPI and does what lib/radio leaves to the board (radio.h): standby, SMPS, the TCXO on PB0, the
 * calibration, the TX clamp workaround and the RF switch on PA4/PA5. The sequence follows SUBGRF_Init() and
 * SUBGRF_SetTxParams() of ST's STM32CubeWL radio driver (FW_WL V1.7.0).
 */

typedef enum {
    SUBGHZ_RADIO_OK = 0,
    SUBGHZ_RADIO_ERROR,   /* a SUBGHZ SPI command failed or an argument was invalid; the radio no longer answers */
    SUBGHZ_RADIO_TIMEOUT, /* no TxDone within the time limit */
} subghz_radio_status_t;

/*
 * Wakes the radio, sets it up for the board and configures LoRa with p for frames of payload_len bytes. Leaves the
 * radio in standby with the RF switch off.
 */
subghz_radio_status_t subghz_radio_init(SUBGHZ_HandleTypeDef *hsubghz, const lora_params_t *p, uint8_t payload_len);

/* Result of subghz_radio_poll_rx(). */
typedef enum {
    SUBGHZ_RX_NONE = 0,  /* nothing received since the last call */
    SUBGHZ_RX_FRAME,     /* a frame with a correct radio CRC */
    SUBGHZ_RX_CRC_ERROR, /* a frame with a wrong radio CRC; only RSSI and SNR are valid */
    SUBGHZ_RX_ERROR,     /* a SUBGHZ SPI command failed: the radio no longer answers until the next start-up */
} subghz_rx_result_t;

/* Switches the RF switch to receive and starts continuous reception; the radio stays in RX after every frame. */
subghz_radio_status_t subghz_radio_start_rx(SUBGHZ_HandleTypeDef *hsubghz);

/*
 * Checks once whether a frame has arrived. For SUBGHZ_RX_FRAME, copies its len bytes (at most buf_size) into buf; for
 * SUBGHZ_RX_FRAME and SUBGHZ_RX_CRC_ERROR, sets rssi_pkt and snr_pkt to the raw Get_PacketStatus bytes (convert them
 * with radio_rssi_half_db() and radio_snr_quarter_db() of lib/radio).
 */
subghz_rx_result_t subghz_radio_poll_rx(SUBGHZ_HandleTypeDef *hsubghz, uint8_t *buf, uint8_t buf_size, uint8_t *len,
                                        uint8_t *rssi_pkt, uint8_t *snr_pkt);

/*
 * Sends len bytes (the payload_len given to subghz_radio_init) and waits up to timeout_ms for TxDone. irq_status, if
 * not NULL, gets the raw IRQ status of the radio after the transmission. Leaves the radio in standby with the RF
 * switch off.
 */
subghz_radio_status_t subghz_radio_transmit(SUBGHZ_HandleTypeDef *hsubghz, const uint8_t *buf, uint8_t len,
                                            uint32_t timeout_ms, uint16_t *irq_status);

/* Airtime check (#21): processor cycles from Set_Tx to TxDone of the last successful subghz_radio_transmit(). */
extern uint32_t subghz_radio_tx_cycles;

#endif /* SUBGHZ_RADIO_H */
