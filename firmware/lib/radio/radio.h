#ifndef RADIO_H
#define RADIO_H

#include <stddef.h>
#include <stdint.h>

#include "airtime/airtime.h"

/*
 * Hardware-independent STM32WLE5 sub-GHz radio (SX126x command set) command encoding and packet status
 * conversion (C11, integer arithmetic only, no HAL).
 *
 * This module computes the SPI command bytes for configuring the LoRa radio from a lora_params_t
 * (decision D13) and converts raw Get_PacketStatus bytes into the integer units expected by
 * lib/gateway. A thin board layer sends the commands over the internal SUBGHZ SPI.
 *
 * What is NOT here and belongs to the board layer (Wio-E5 mini / STM32WLE5JC):
 * - Standby mode transitions (Set_Standby before configuration and between TX/RX operations).
 * - Power regulator selection (Set_RegulatorMode for the internal SMPS).
 * - TCXO supply and startup control on PB0 (and Set_TcxoMode before calibrating the radio).
 * - External RF switch control on PA4 and PA5 (RX: PA4 = 1, PA5 = 0; TX: PA4 = 0, PA5 = 1).
 * - TX clamp errata workaround on register 0x08D8 (requires a read-modify-write over SPI).
 * - SPI transactions for TX/RX execution (Write_Buffer, Set_Tx, Set_Rx, Get_IrqStatus, Clear_IrqStatus,
 *   Get_RxBufferStatus, Read_Buffer) and reading Get_PacketStatus.
 */

/* Maximum number of parameter bytes in a single encoded radio command. */
#define RADIO_CMD_PARAMS_MAX 8U

/* Number of commands produced by radio_config_commands(). */
#define RADIO_CONFIG_COMMANDS 11U

/* STM32WLE5 / SX126x command opcodes used by radio_config_commands(). */
#define RADIO_CMD_CFG_DIO_IRQ             0x08U
#define RADIO_CMD_WRITE_REGISTER          0x0DU
#define RADIO_CMD_SET_RF_FREQUENCY        0x86U
#define RADIO_CMD_SET_PACKET_TYPE         0x8AU
#define RADIO_CMD_SET_MODULATION_PARAMS   0x8BU
#define RADIO_CMD_SET_PACKET_PARAMS       0x8CU
#define RADIO_CMD_SET_TX_PARAMS           0x8EU
#define RADIO_CMD_SET_BUFFER_BASE_ADDRESS 0x8FU
#define RADIO_CMD_SET_PA_CONFIG           0x95U
#define RADIO_CMD_CALIBRATE_IMAGE         0x98U

typedef struct {
    uint8_t opcode;
    uint8_t len;
    uint8_t params[RADIO_CMD_PARAMS_MAX];
} radio_cmd_t;

/*
 * Encodes the 11 STM32WLE5 / SX126x configuration commands for LoRa operation in order:
 *   1. Calibrate_Image       (0x98) - image calibration band for p->frequency_hz
 *   2. Set_PacketType        (0x8A) - LoRa (0x01)
 *   3. Set_RfFrequency       (0x86) - 4-byte RF frequency word
 *   4. Set_PaConfig          (0x95) - high-power PA (RFO_HP, the only PA on Wio-E5)
 *   5. Write_Register        (0x0D) - OCP register 0x08E7 = 0x38 (high-power PA limit)
 *   6. Set_TxParams          (0x8E) - TX power (two's complement dBm) and 40 us ramp (0x02)
 *   7. Set_BufferBaseAddress (0x8F) - TX base 0x00, RX base 0x00
 *   8. Set_ModulationParams  (0x8B) - SF, bandwidth code, coding rate, LDRO
 *   9. Set_PacketParams      (0x8C) - preamble, header type, payload_len, CRC, normal IQ
 *  10. Write_Register        (0x0D) - LoRa sync word registers 0x0740..0x0741
 *  11. Cfg_DioIrq            (0x08) - TxDone, RxDone, HeaderErr, CrcErr, Timeout on IRQ line
 *
 * Returns RADIO_CONFIG_COMMANDS (11) on success. Returns 0 and writes nothing to cmds if p or cmds
 * is NULL, max_cmds < RADIO_CONFIG_COMMANDS, p has parameters that airtime_us() would reject,
 * p->frequency_hz is outside 150..960 MHz or below the supported image calibration bands (<= 425 MHz),
 * or p->tx_power_dbm is outside -9..22 dBm.
 */
size_t radio_config_commands(const lora_params_t *p, uint8_t payload_len, radio_cmd_t *cmds, size_t max_cmds);

/*
 * Encodes a LoRa sync word byte into the two SX126x sync word register bytes written at 0x0740..0x0741
 * (e.g. 0x12 private -> 0x14, 0x24; 0x34 public LoRaWAN -> 0x34, 0x44). Does nothing if out is NULL.
 */
void radio_sync_word_registers(uint8_t sync_word, uint8_t out[2]);

/*
 * Converts an RF carrier frequency in Hz into the 4-byte big-endian SX126x frequency word
 * floor(frequency_hz * 2^25 / 32000000). Does nothing if out is NULL.
 */
void radio_frequency_word(uint32_t frequency_hz, uint8_t out[4]);

/*
 * Converts Get_PacketStatus byte 0 (RssiPkt, where RSSI = -RssiPkt / 2 dBm) into signed 0.5 dB steps
 * (-RssiPkt) as expected by gateway_line_frame() and gateway_line_crc_error().
 */
int16_t radio_rssi_half_db(uint8_t rssi_pkt);

/*
 * Converts Get_PacketStatus byte 1 (SnrPkt, two's complement in 0.25 dB steps) into signed 0.25 dB
 * steps as expected by gateway_line_frame() and gateway_line_crc_error().
 */
int8_t radio_snr_quarter_db(uint8_t snr_pkt);

#endif /* RADIO_H */
