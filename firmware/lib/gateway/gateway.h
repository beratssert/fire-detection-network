#ifndef GATEWAY_H
#define GATEWAY_H

#include <stddef.h>
#include <stdint.h>

/*
 * Lines that the gateway sends to the laptop over USB serial (docs/serial-protocol.md, decision D9).
 *
 * This module only formats the lines; it does not touch the hardware, so it is unit tested on the host. The radio and
 * UART code of the gateway call it and transmit the result unchanged.
 *
 * The numbers are written with integer arithmetic, so the firmware needs no floating-point printf. RSSI and SNR are
 * therefore passed in the steps of the radio (STM32WL sub-GHz radio, GetPacketStatus): RSSI in steps of 0.5 dB and SNR
 * in steps of 0.25 dB. Example: rssi_half_db = -175 is written as "-87.5", snr_quarter_db = -10 as "-2.50".
 *
 * Mind the sign of the RSSI: GetPacketStatus reports RssiPkt as a positive number, and the RSSI is -RssiPkt / 2 dBm.
 * Pass rssi_half_db = -(int16_t)RssiPkt. SnrPkt is already signed: pass snr_quarter_db = (int8_t)SnrPkt.
 *
 * Every function writes one complete line including the final '\n', followed by a terminating '\0', and returns the
 * length of the line without the '\0'. It returns 0 and writes nothing useful if an argument is invalid or the line
 * does not fit into the buffer; a buffer of GATEWAY_LINE_MAX bytes is always large enough.
 */

/* Largest frame the LoRa radio can receive, in bytes. */
#define GATEWAY_FRAME_MAX 255U

/* Largest firmware version string accepted by gateway_line_start, in characters. */
#define GATEWAY_FW_VERSION_MAX 40U

/*
 * Buffer size that holds every line, including '\n' and '\0':
 * "F," + RSSI (at most "-16384.0") + "," + SNR (at most "-32.00") + "," + auth (at most "bad_tag") + "," + hex + "\n".
 */
#define GATEWAY_LINE_MAX (2U + 8U + 1U + 6U + 1U + 7U + 1U + 2U * GATEWAY_FRAME_MAX + 1U + 1U)

/* Authentication result of a frame (field "auth"). M1 and M2 always use GATEWAY_AUTH_NONE. */
typedef enum {
    GATEWAY_AUTH_NONE = 0, /* "none": no tag check */
    GATEWAY_AUTH_OK,       /* "ok" */
    GATEWAY_AUTH_BAD_TAG,  /* "bad_tag" */
    GATEWAY_AUTH_REPLAY    /* "replay" */
} gateway_auth_t;

/*
 * Frame line "F,<rssi>,<snr>,<auth>,<frame hex>\n" for a frame received with a correct radio CRC, whatever its length
 * or content. frame may be NULL only if frame_len is 0; frame_len must not exceed GATEWAY_FRAME_MAX.
 */
size_t gateway_line_frame(char *buf, size_t buf_size, int16_t rssi_half_db, int8_t snr_quarter_db,
                          gateway_auth_t auth, const uint8_t *frame, size_t frame_len);

/*
 * Diagnostic line "# start role=gateway fw=<fw_version>\n", sent after every start-up. fw_version is the git commit
 * hash of the firmware; it must be 1 to GATEWAY_FW_VERSION_MAX characters from [0-9A-Za-z._-], so that it cannot
 * break the line.
 */
size_t gateway_line_start(char *buf, size_t buf_size, const char *fw_version);

/* Diagnostic line "# crc_error rssi=<rssi> snr=<snr>\n" for a frame received with a wrong CRC. */
size_t gateway_line_crc_error(char *buf, size_t buf_size, int16_t rssi_half_db, int8_t snr_quarter_db);

/*
 * Diagnostic line "# radio_error\n": the radio could not be set up or stopped answering. The gateway sends it once and
 * receives nothing more until the next start-up.
 */
size_t gateway_line_radio_error(char *buf, size_t buf_size);

/* Diagnostic line "# overflow dropped=<dropped>\n" after lines were dropped because the transmit buffer was full. */
size_t gateway_line_overflow(char *buf, size_t buf_size, uint32_t dropped);

#endif /* GATEWAY_H */
