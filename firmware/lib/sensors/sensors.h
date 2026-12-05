#ifndef SENSORS_H
#define SENSORS_H

#include <stddef.h>
#include <stdint.h>

/*
 * Sensor interface, simulated source and alarm threshold evaluation.
 *
 * Units, sentinel ("not available") values, message types and alarm flag bits
 * follow docs/frame-format.md (decision D4).
 *
 * The default thresholds are M1 firmware configuration for testing the alarm
 * logic, not part of the interface contract; final thresholds are decided in
 * M5 with the real sensors.
 */

/* "Not available" sentinel values (docs/frame-format.md). */
#define SENSOR_TEMP_NA     ((int16_t)INT16_MIN)
#define SENSOR_HUMIDITY_NA ((uint16_t)UINT16_MAX)
#define SENSOR_GAS_NA      ((uint32_t)UINT32_MAX)
#define SENSOR_BATTERY_NA  ((uint16_t)UINT16_MAX)

/* Message types (docs/frame-format.md). */
#define SENSOR_MSG_HEARTBEAT ((uint8_t)1U)
#define SENSOR_MSG_ALARM     ((uint8_t)2U)

/* Alarm flag bits (docs/frame-format.md); bits 3-7 are always 0. */
#define ALARM_FLAG_NONE     ((uint8_t)0x00U)
#define ALARM_FLAG_TEMP     ((uint8_t)(1U << 0))
#define ALARM_FLAG_HUMIDITY ((uint8_t)(1U << 1))
#define ALARM_FLAG_GAS      ((uint8_t)(1U << 2))

/*
 * Default M1 alarm thresholds (see Issue #22 for literature rationale):
 * - Temperature >= 55.00 degC (EN 54-5 Class A1/A2 static range: 54-65 degC).
 * - Humidity <= 20.00 %RH (below 30-30-30 high-risk bound to reduce false alarms).
 * - Gas resistance <= 20000 ohm (MOx resistance drops sharply in smoke/VOCs;
 *   consistent with docs/frame-format.md examples).
 */
#define ALARM_DEFAULT_TEMP_C_X100      ((int16_t)5500)
#define ALARM_DEFAULT_HUMIDITY_RH_X100 ((uint16_t)2000U)
#define ALARM_DEFAULT_GAS_OHM          ((uint32_t)20000U)

typedef enum {
    SENSOR_OK = 0,
    SENSOR_ERR_INVALID_ARG = -1,
    SENSOR_ERR_READ_FAILED = -2
} sensor_status_t;

typedef struct {
    int16_t temperature_c_x100;  /* 0.01 degC, SENSOR_TEMP_NA if unavailable */
    uint16_t humidity_rh_x100;   /* 0.01 %RH, SENSOR_HUMIDITY_NA if unavailable */
    uint32_t gas_resistance_ohm; /* ohm, SENSOR_GAS_NA if unavailable */
    uint16_t battery_mv;         /* mV, SENSOR_BATTERY_NA if unavailable */
} sensor_reading_t;

typedef sensor_status_t (*sensor_read_fn)(void *ctx, sensor_reading_t *out);

typedef struct {
    sensor_read_fn read;
    void *ctx;
} sensor_source_t;

typedef struct {
    int16_t temp_min_c_x100;       /* alarm when temperature >= temp_min_c_x100 */
    uint16_t humidity_max_rh_x100; /* alarm when humidity <= humidity_max_rh_x100 */
    uint32_t gas_max_ohm;          /* alarm when gas_resistance <= gas_max_ohm */
} alarm_thresholds_t;

typedef struct {
    uint8_t msg_type;    /* SENSOR_MSG_HEARTBEAT (1) or SENSOR_MSG_ALARM (2) */
    uint8_t alarm_flags; /* bitmask of ALARM_FLAG_* */
} alarm_decision_t;

typedef struct {
    const sensor_reading_t *samples;
    size_t count;
    size_t index;
} sensor_sim_t;

/* Returns the default M1 alarm thresholds. */
alarm_thresholds_t alarm_thresholds_default(void);

/*
 * Evaluates a single reading against the configured thresholds and returns the
 * alarm flags bitmask (bits 0-2). Unavailable readings never set a flag.
 * Returns ALARM_FLAG_NONE if reading or thresholds is NULL.
 */
uint8_t alarm_evaluate_flags(const sensor_reading_t *reading, const alarm_thresholds_t *thresholds);

/*
 * Evaluates a reading and returns both the alarm flags and the resulting
 * message type (SENSOR_MSG_ALARM if any flag is set, else SENSOR_MSG_HEARTBEAT).
 */
alarm_decision_t alarm_evaluate(const sensor_reading_t *reading, const alarm_thresholds_t *thresholds);

/* Reads one sample from a generic sensor source. */
sensor_status_t sensor_read(const sensor_source_t *source, sensor_reading_t *out);

/* Reads one sample from source and evaluates it against thresholds. */
sensor_status_t sensor_sample_and_evaluate(
    const sensor_source_t *source,
    const alarm_thresholds_t *thresholds,
    sensor_reading_t *reading_out,
    alarm_decision_t *decision_out
);

/* Initializes a simulated source with the built-in deterministic sequence. */
void sensor_sim_init_default(sensor_sim_t *sim);

/* Initializes a simulated source with a caller-owned sample sequence. */
sensor_status_t sensor_sim_init(sensor_sim_t *sim, const sensor_reading_t *samples, size_t count);

/* Wraps a simulated source as a generic sensor_source_t. */
sensor_source_t sensor_sim_as_source(sensor_sim_t *sim);

#endif /* SENSORS_H */
