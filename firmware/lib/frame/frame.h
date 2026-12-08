#ifndef FRAME_H
#define FRAME_H

#include <stddef.h>
#include <stdint.h>

/*
 * Encoding of the frame that a node sends (docs/frame-format.md, decision D4).
 *
 * This module only writes the bytes; it does not touch the hardware, so it is unit tested on the host. The node loop
 * fills a frame_t and passes the result of frame_encode unchanged to the radio.
 *
 * M1 and M2 frames have no authentication tag (20 bytes). The tag of M3 is added by a later module after these
 * 20 bytes, so this encoding stays the same.
 *
 * The "not available" values of the readings (SENSOR_*_NA) and the alarm flag bits (ALARM_FLAG_*) are defined in
 * sensors/sensors.h; this module writes the values it is given.
 */

/* Length of a frame without the authentication tag (M1, M2), in bytes. */
#define FRAME_LEN_NO_TAG 20U

/* Message types (docs/frame-format.md). 0 and 3-255 are reserved and are not encoded. */
#define FRAME_MSG_HEARTBEAT ((uint8_t)1U)
#define FRAME_MSG_ALARM     ((uint8_t)2U)

/* Alarm flag bits that may be set (bits 0-2); bits 3-7 must be 0. */
#define FRAME_ALARM_FLAGS_MASK ((uint8_t)0x07U)

typedef struct {
    uint16_t node_id;            /* source node */
    uint8_t hop_count;           /* the source writes 1; 0 is not valid */
    uint8_t epoch_low;           /* low byte of the epoch */
    uint32_t counter;            /* increases with every frame of the node */
    uint8_t msg_type;            /* FRAME_MSG_HEARTBEAT or FRAME_MSG_ALARM */
    uint8_t alarm_flags;         /* bits 0-2, see FRAME_ALARM_FLAGS_MASK */
    int16_t temperature_c_x100;  /* 0.01 degC */
    uint16_t humidity_rh_x100;   /* 0.01 %RH */
    uint32_t gas_resistance_ohm; /* ohm */
    uint16_t battery_mv;         /* mV */
} frame_t;

/*
 * Writes the frame without the authentication tag into buf, all multi-byte fields little endian, and returns
 * FRAME_LEN_NO_TAG. Returns 0 and writes nothing if buf or frame is NULL, buf_size is smaller than FRAME_LEN_NO_TAG,
 * the message type is reserved, an alarm flag bit outside FRAME_ALARM_FLAGS_MASK is set or the hop count is 0, so that
 * a frame the receiver would reject is never sent.
 */
size_t frame_encode(uint8_t *buf, size_t buf_size, const frame_t *frame);

#endif /* FRAME_H */
