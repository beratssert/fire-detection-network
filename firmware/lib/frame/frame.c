#include "frame/frame.h"

/* Offsets in the frame (docs/frame-format.md); the data field starts at offset 8. */
#define OFF_NODE_ID     0U
#define OFF_HOP_COUNT   2U
#define OFF_EPOCH_LOW   3U
#define OFF_COUNTER     4U
#define OFF_MSG_TYPE    8U
#define OFF_ALARM_FLAGS 9U
#define OFF_TEMPERATURE 10U
#define OFF_HUMIDITY    12U
#define OFF_GAS         14U
#define OFF_BATTERY     18U

static void put_u16_le(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFFU);
    p[1] = (uint8_t)(v >> 8);
}

static void put_u32_le(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFFU);
    p[1] = (uint8_t)((v >> 8) & 0xFFU);
    p[2] = (uint8_t)((v >> 16) & 0xFFU);
    p[3] = (uint8_t)(v >> 24);
}

size_t frame_encode(uint8_t *buf, size_t buf_size, const frame_t *frame)
{
    if (buf == NULL || frame == NULL || buf_size < FRAME_LEN_NO_TAG) {
        return 0U;
    }
    if (frame->msg_type != FRAME_MSG_HEARTBEAT && frame->msg_type != FRAME_MSG_ALARM) {
        return 0U;
    }
    if ((frame->alarm_flags & (uint8_t)~FRAME_ALARM_FLAGS_MASK) != 0U || frame->hop_count == 0U) {
        return 0U;
    }

    put_u16_le(&buf[OFF_NODE_ID], frame->node_id);
    buf[OFF_HOP_COUNT] = frame->hop_count;
    buf[OFF_EPOCH_LOW] = frame->epoch_low;
    put_u32_le(&buf[OFF_COUNTER], frame->counter);
    buf[OFF_MSG_TYPE] = frame->msg_type;
    buf[OFF_ALARM_FLAGS] = frame->alarm_flags;
    /* Two's complement bit pattern of the signed temperature, e.g. -32768 -> 0x8000. */
    put_u16_le(&buf[OFF_TEMPERATURE], (uint16_t)frame->temperature_c_x100);
    put_u16_le(&buf[OFF_HUMIDITY], frame->humidity_rh_x100);
    put_u32_le(&buf[OFF_GAS], frame->gas_resistance_ohm);
    put_u16_le(&buf[OFF_BATTERY], frame->battery_mv);
    return FRAME_LEN_NO_TAG;
}
