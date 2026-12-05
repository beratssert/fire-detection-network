#include "sensors/sensors.h"

/*
 * Built-in deterministic sequence for the M1 simulated sensor source.
 * Samples 0 and 1 match the example readings in docs/frame-format.md.
 */
static const sensor_reading_t DEFAULT_SIM_SAMPLES[] = {
    /* 0: Normal ambient heartbeat (docs/frame-format.md example 1). */
    { .temperature_c_x100 = 2740, .humidity_rh_x100 = 4500U, .gas_resistance_ohm = 100000U, .battery_mv = 3300U },
    /* 1: Gas drop alarm (docs/frame-format.md example 2). */
    { .temperature_c_x100 = 2741, .humidity_rh_x100 = 4490U, .gas_resistance_ohm = 12000U, .battery_mv = 3298U },
    /* 2: High temperature alarm. */
    { .temperature_c_x100 = 6000, .humidity_rh_x100 = 3500U, .gas_resistance_ohm = 95000U, .battery_mv = 3295U },
    /* 3: Low humidity alarm. */
    { .temperature_c_x100 = 3800, .humidity_rh_x100 = 1500U, .gas_resistance_ohm = 90000U, .battery_mv = 3292U },
    /* 4: Combined fire plume (temperature + humidity + gas). */
    { .temperature_c_x100 = 6500, .humidity_rh_x100 = 1200U, .gas_resistance_ohm = 8000U, .battery_mv = 3290U }
};

static sensor_status_t sensor_sim_read(void *ctx, sensor_reading_t *out)
{
    sensor_sim_t *sim = (sensor_sim_t *)ctx;
    if ((sim == NULL) || (out == NULL) || (sim->samples == NULL) || (sim->count == 0U)) {
        return SENSOR_ERR_INVALID_ARG;
    }

    *out = sim->samples[sim->index];
    sim->index = (sim->index + 1U) % sim->count;
    return SENSOR_OK;
}

alarm_thresholds_t alarm_thresholds_default(void)
{
    alarm_thresholds_t thresholds = {
        .temp_min_c_x100 = ALARM_DEFAULT_TEMP_C_X100,
        .humidity_max_rh_x100 = ALARM_DEFAULT_HUMIDITY_RH_X100,
        .gas_max_ohm = ALARM_DEFAULT_GAS_OHM
    };
    return thresholds;
}

uint8_t alarm_evaluate_flags(const sensor_reading_t *reading, const alarm_thresholds_t *thresholds)
{
    if ((reading == NULL) || (thresholds == NULL)) {
        return ALARM_FLAG_NONE;
    }

    uint8_t flags = ALARM_FLAG_NONE;

    if ((reading->temperature_c_x100 != SENSOR_TEMP_NA) &&
        (reading->temperature_c_x100 >= thresholds->temp_min_c_x100)) {
        flags |= ALARM_FLAG_TEMP;
    }

    if ((reading->humidity_rh_x100 != SENSOR_HUMIDITY_NA) &&
        (reading->humidity_rh_x100 <= thresholds->humidity_max_rh_x100)) {
        flags |= ALARM_FLAG_HUMIDITY;
    }

    if ((reading->gas_resistance_ohm != SENSOR_GAS_NA) &&
        (reading->gas_resistance_ohm <= thresholds->gas_max_ohm)) {
        flags |= ALARM_FLAG_GAS;
    }

    return flags;
}

alarm_decision_t alarm_evaluate(const sensor_reading_t *reading, const alarm_thresholds_t *thresholds)
{
    uint8_t flags = alarm_evaluate_flags(reading, thresholds);
    alarm_decision_t decision = {
        .msg_type = (flags != ALARM_FLAG_NONE) ? SENSOR_MSG_ALARM : SENSOR_MSG_HEARTBEAT,
        .alarm_flags = flags
    };
    return decision;
}

sensor_status_t sensor_read(const sensor_source_t *source, sensor_reading_t *out)
{
    if ((source == NULL) || (source->read == NULL) || (out == NULL)) {
        return SENSOR_ERR_INVALID_ARG;
    }
    return source->read(source->ctx, out);
}

sensor_status_t sensor_sample_and_evaluate(
    const sensor_source_t *source,
    const alarm_thresholds_t *thresholds,
    sensor_reading_t *reading_out,
    alarm_decision_t *decision_out
)
{
    if ((thresholds == NULL) || (reading_out == NULL) || (decision_out == NULL)) {
        return SENSOR_ERR_INVALID_ARG;
    }

    sensor_status_t status = sensor_read(source, reading_out);
    if (status != SENSOR_OK) {
        return status;
    }

    *decision_out = alarm_evaluate(reading_out, thresholds);
    return SENSOR_OK;
}

void sensor_sim_init_default(sensor_sim_t *sim)
{
    if (sim == NULL) {
        return;
    }
    sim->samples = DEFAULT_SIM_SAMPLES;
    sim->count = sizeof(DEFAULT_SIM_SAMPLES) / sizeof(DEFAULT_SIM_SAMPLES[0]);
    sim->index = 0U;
}

sensor_status_t sensor_sim_init(sensor_sim_t *sim, const sensor_reading_t *samples, size_t count)
{
    if ((sim == NULL) || (samples == NULL) || (count == 0U)) {
        return SENSOR_ERR_INVALID_ARG;
    }
    sim->samples = samples;
    sim->count = count;
    sim->index = 0U;
    return SENSOR_OK;
}

sensor_source_t sensor_sim_as_source(sensor_sim_t *sim)
{
    sensor_source_t source = {
        .read = sensor_sim_read,
        .ctx = sim
    };
    return source;
}
