#ifndef NODE_H
#define NODE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "frame/frame.h"
#include "sensors/sensors.h"

/*
 * Node loop of a leaf node in M1: what to send and when it is due (agreed in #18, firmware/README.md).
 *
 * The node does not read the clock or the radio itself: the caller wakes it every NODE_SAMPLE_INTERVAL_S, reads the
 * sensors and passes the time and the reading to node_step, which returns the frames to send. A separate transmit layer
 * puts them on air (M1: at once, without acknowledgement; M2: in the listen slots), so only that layer changes in M2.
 *
 * - Temperature and humidity are taken from every reading, the gas resistance only every NODE_GAS_INTERVAL_S; in
 *   between, the last measured gas resistance is sent and evaluated again (D15).
 * - Alarm (FRAME_MSG_ALARM) while temperature or gas is beyond its threshold: sent when an alarm starts (not before
 *   the next due time of a recent alarm) and then every NODE_ALARM_MIN_INTERVAL_S on a fixed schedule while it lasts
 *   (missed slots are not sent twice; a new alarm after the condition clears starts a new schedule). Low humidity alone
 *   sets its flag in every frame but makes no alarm.
 * - Heartbeat (FRAME_MSG_HEARTBEAT) at the first step and then every NODE_HEARTBEAT_INTERVAL_S on a fixed schedule.
 * - If both are due, the alarm comes first. Hop count 1, epoch 1, counter from 0, +1 per frame.
 *
 * Times are seconds from any start point, as uint32_t; differences are taken modulo 2^32, so a wrap of the clock is
 * harmless. Every interval must be at least 1 s and below 2^31 s.
 */

/* Default intervals (compile-time configuration; shorter values for bench tests). */
#ifndef NODE_SAMPLE_INTERVAL_S
#define NODE_SAMPLE_INTERVAL_S 60U
#endif
#ifndef NODE_GAS_INTERVAL_S
#define NODE_GAS_INTERVAL_S 300U
#endif
#ifndef NODE_HEARTBEAT_INTERVAL_S
#define NODE_HEARTBEAT_INTERVAL_S 3600U
#endif
#ifndef NODE_ALARM_MIN_INTERVAL_S
#define NODE_ALARM_MIN_INTERVAL_S 60U
#endif

/* Epoch (low byte) and hop count that a source node writes in M1. */
#define NODE_EPOCH_M1     ((uint8_t)1U)
#define NODE_HOP_COUNT_SOURCE ((uint8_t)1U)

/* Most frames that one step returns: an alarm and a heartbeat. */
#define NODE_FRAMES_PER_STEP_MAX 2U

typedef struct {
    uint16_t node_id;
    uint32_t gas_interval_s;
    uint32_t heartbeat_interval_s;
    uint32_t alarm_min_interval_s;
    alarm_thresholds_t thresholds;
} node_config_t;

/* State of the node loop; fields are private to node.c. */
typedef struct {
    node_config_t config;
    bool started;
    uint32_t counter;
    uint32_t next_gas_s;
    uint32_t next_heartbeat_s;
    bool alarm_sent;
    bool alarm_active;
    uint32_t next_alarm_s;
    uint32_t gas_resistance_ohm; /* last measured gas resistance */
} node_t;

/* Default configuration: the NODE_*_INTERVAL_S values and alarm_thresholds_default(). */
node_config_t node_config_default(uint16_t node_id);

/* Starts the node loop; returns false (and leaves node unusable) if an argument or an interval is invalid. */
bool node_init(node_t *node, const node_config_t *config);

/*
 * One step of the node loop at time now_s with the sensor reading taken at that time. Writes up to
 * NODE_FRAMES_PER_STEP_MAX encoded frames into frames, in the order they are to be sent, and returns their number.
 * Returns 0 without changing the state if an argument is NULL or max_frames is below NODE_FRAMES_PER_STEP_MAX.
 */
size_t node_step(node_t *node, uint32_t now_s, const sensor_reading_t *reading,
                 uint8_t frames[][FRAME_LEN_NO_TAG], size_t max_frames);

#endif /* NODE_H */
