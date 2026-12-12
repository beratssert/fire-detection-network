#include "node/node.h"

#include <string.h>

#define INTERVAL_MAX_S 0x7FFFFFFFU

/* true if time t has reached deadline, modulo 2^32 (both within 2^31 s of each other). */
static bool reached(uint32_t t, uint32_t deadline)
{
    return (uint32_t)(t - deadline) <= INTERVAL_MAX_S;
}

static bool interval_valid(uint32_t interval_s)
{
    return interval_s >= 1U && interval_s <= INTERVAL_MAX_S;
}

node_config_t node_config_default(uint16_t node_id)
{
    node_config_t config = {
        .node_id = node_id,
        .gas_interval_s = NODE_GAS_INTERVAL_S,
        .heartbeat_interval_s = NODE_HEARTBEAT_INTERVAL_S,
        .alarm_min_interval_s = NODE_ALARM_MIN_INTERVAL_S,
        .thresholds = alarm_thresholds_default(),
    };
    return config;
}

bool node_init(node_t *node, const node_config_t *config)
{
    if (node == NULL || config == NULL) {
        return false;
    }
    if (!interval_valid(config->gas_interval_s) || !interval_valid(config->heartbeat_interval_s) ||
        !interval_valid(config->alarm_min_interval_s)) {
        return false;
    }
    memset(node, 0, sizeof *node);
    node->config = *config;
    node->gas_resistance_ohm = SENSOR_GAS_NA;
    return true;
}

/* Moves a schedule past now_s in whole intervals, so that it keeps its phase. */
static uint32_t next_after(uint32_t deadline, uint32_t now_s, uint32_t interval_s)
{
    uint32_t missed = (uint32_t)(now_s - deadline) / interval_s;
    return deadline + (missed + 1U) * interval_s;
}

static void build(node_t *node, uint8_t msg_type, uint8_t flags, const sensor_reading_t *reading,
                  uint8_t out[FRAME_LEN_NO_TAG])
{
    frame_t frame = {
        .node_id = node->config.node_id,
        .hop_count = NODE_HOP_COUNT_SOURCE,
        .epoch_low = NODE_EPOCH_M1,
        .counter = node->counter,
        .msg_type = msg_type,
        .alarm_flags = flags,
        .temperature_c_x100 = reading->temperature_c_x100,
        .humidity_rh_x100 = reading->humidity_rh_x100,
        .gas_resistance_ohm = node->gas_resistance_ohm,
        .battery_mv = reading->battery_mv,
    };
    /* Cannot fail: the message type is valid, flags come from alarm_evaluate_flags (bits 0-2), hop count is 1. */
    (void)frame_encode(out, FRAME_LEN_NO_TAG, &frame);
    node->counter++;
}

size_t node_step(node_t *node, uint32_t now_s, const sensor_reading_t *reading,
                 uint8_t frames[][FRAME_LEN_NO_TAG], size_t max_frames)
{
    if (node == NULL || reading == NULL || frames == NULL || max_frames < NODE_FRAMES_PER_STEP_MAX) {
        return 0U;
    }
    const node_config_t *cfg = &node->config;
    if (!node->started) {
        node->started = true;
        node->next_gas_s = now_s;
        node->next_heartbeat_s = now_s;
    }

    if (reached(now_s, node->next_gas_s)) {
        node->gas_resistance_ohm = reading->gas_resistance_ohm;
        node->next_gas_s = next_after(node->next_gas_s, now_s, cfg->gas_interval_s);
    }

    sensor_reading_t evaluated = *reading;
    evaluated.gas_resistance_ohm = node->gas_resistance_ohm;
    uint8_t flags = alarm_evaluate_flags(&evaluated, &cfg->thresholds);

    size_t n = 0U;
    bool alarm = (flags & (ALARM_FLAG_TEMP | ALARM_FLAG_GAS)) != 0U;
    if (!alarm) {
        node->alarm_active = false;
        if (node->alarm_sent && reached(now_s, node->next_alarm_s)) {
            node->alarm_sent = false;
        }
    } else if (!node->alarm_sent || reached(now_s, node->next_alarm_s)) {
        build(node, FRAME_MSG_ALARM, flags, reading, frames[n++]);
        if (node->alarm_active) {
            node->next_alarm_s = next_after(node->next_alarm_s, now_s, cfg->alarm_min_interval_s);
        } else {
            node->alarm_sent = true;
            node->alarm_active = true;
            node->next_alarm_s = now_s + cfg->alarm_min_interval_s;
        }
    }
    if (reached(now_s, node->next_heartbeat_s)) {
        build(node, FRAME_MSG_HEARTBEAT, flags, reading, frames[n++]);
        node->next_heartbeat_s = next_after(node->next_heartbeat_s, now_s, cfg->heartbeat_interval_s);
    }
    return n;
}
