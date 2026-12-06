#include "sensors/sensors.h"
#include "unity.h"

/*
 * Fixed thresholds used by logic, example and simulator tests so changing the
 * default M1 values in sensors.h does not break unrelated unit tests.
 */
static const alarm_thresholds_t TEST_THRESHOLDS = {
    .temp_min_c_x100 = 5500,
    .humidity_max_rh_x100 = 2000U,
    .gas_max_ohm = 20000U
};

void setUp(void) {}
void tearDown(void) {}

static sensor_status_t failing_sensor_read(void *ctx, sensor_reading_t *out)
{
    (void)ctx;
    (void)out;
    return SENSOR_ERR_READ_FAILED;
}

static void test_default_thresholds_match_m1_config(void)
{
    alarm_thresholds_t t = alarm_thresholds_default();
    TEST_ASSERT_EQUAL_INT16(ALARM_DEFAULT_TEMP_C_X100, t.temp_min_c_x100);
    TEST_ASSERT_EQUAL_UINT16(ALARM_DEFAULT_HUMIDITY_RH_X100, t.humidity_max_rh_x100);
    TEST_ASSERT_EQUAL_UINT32(ALARM_DEFAULT_GAS_OHM, t.gas_max_ohm);
}

static void test_frame_format_example_heartbeat(void)
{
    sensor_reading_t r = {
        .temperature_c_x100 = 2740,
        .humidity_rh_x100 = 4500U,
        .gas_resistance_ohm = 100000U,
        .battery_mv = 3300U
    };

    alarm_decision_t d = alarm_evaluate(&r, &TEST_THRESHOLDS);
    TEST_ASSERT_FALSE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, d.alarm_flags);
}

static void test_frame_format_example_gas_alarm(void)
{
    sensor_reading_t r = {
        .temperature_c_x100 = 2741,
        .humidity_rh_x100 = 4490U,
        .gas_resistance_ohm = 12000U,
        .battery_mv = 3298U
    };

    alarm_decision_t d = alarm_evaluate(&r, &TEST_THRESHOLDS);
    TEST_ASSERT_TRUE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_GAS, d.alarm_flags);
}

static void test_temperature_threshold_boundaries(void)
{
    const alarm_thresholds_t t = TEST_THRESHOLDS;
    sensor_reading_t r = {
        .temperature_c_x100 = t.temp_min_c_x100,
        .humidity_rh_x100 = (uint16_t)(t.humidity_max_rh_x100 + 1000U),
        .gas_resistance_ohm = t.gas_max_ohm + 10000U,
        .battery_mv = 3300U
    };

    /* Exact threshold does not exceed it (strict >). */
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.temperature_c_x100 = (int16_t)(t.temp_min_c_x100 - 1);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.temperature_c_x100 = -1000;
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.temperature_c_x100 = (int16_t)(t.temp_min_c_x100 + 1);
    alarm_decision_t d = alarm_evaluate(&r, &t);
    TEST_ASSERT_TRUE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_TEMP, d.alarm_flags);
}

static void test_humidity_threshold_boundaries(void)
{
    const alarm_thresholds_t t = TEST_THRESHOLDS;
    sensor_reading_t r = {
        .temperature_c_x100 = (int16_t)(t.temp_min_c_x100 - 1000),
        .humidity_rh_x100 = t.humidity_max_rh_x100,
        .gas_resistance_ohm = t.gas_max_ohm + 10000U,
        .battery_mv = 3300U
    };

    /* Exact threshold does not exceed it (strict <). */
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.humidity_rh_x100 = (uint16_t)(t.humidity_max_rh_x100 + 1U);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.humidity_rh_x100 = (uint16_t)(t.humidity_max_rh_x100 - 1U);
    alarm_decision_t d = alarm_evaluate(&r, &t);
    TEST_ASSERT_TRUE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_HUMIDITY, d.alarm_flags);

    r.humidity_rh_x100 = 0U;
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_HUMIDITY, alarm_evaluate_flags(&r, &t));
}

static void test_gas_threshold_boundaries(void)
{
    const alarm_thresholds_t t = TEST_THRESHOLDS;
    sensor_reading_t r = {
        .temperature_c_x100 = (int16_t)(t.temp_min_c_x100 - 1000),
        .humidity_rh_x100 = (uint16_t)(t.humidity_max_rh_x100 + 1000U),
        .gas_resistance_ohm = t.gas_max_ohm,
        .battery_mv = 3300U
    };

    /* Exact threshold does not exceed it (strict <). */
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.gas_resistance_ohm = t.gas_max_ohm + 1U;
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, &t));

    r.gas_resistance_ohm = t.gas_max_ohm - 1U;
    alarm_decision_t d = alarm_evaluate(&r, &t);
    TEST_ASSERT_TRUE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_GAS, d.alarm_flags);

    r.gas_resistance_ohm = 0U;
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_GAS, alarm_evaluate_flags(&r, &t));
}

static void test_combined_alarm_flags_and_reserved_bits_zero(void)
{
    const alarm_thresholds_t t = TEST_THRESHOLDS;
    sensor_reading_t r = {
        .temperature_c_x100 = (int16_t)(t.temp_min_c_x100 + 1000),
        .humidity_rh_x100 = (uint16_t)(t.humidity_max_rh_x100 - 1000U),
        .gas_resistance_ohm = t.gas_max_ohm - 15000U,
        .battery_mv = 3200U
    };

    alarm_decision_t d = alarm_evaluate(&r, &t);
    TEST_ASSERT_TRUE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8((uint8_t)(ALARM_FLAG_TEMP | ALARM_FLAG_HUMIDITY | ALARM_FLAG_GAS), d.alarm_flags);
    TEST_ASSERT_EQUAL_UINT8(0U, (uint8_t)(d.alarm_flags & 0xF8U));
}

static void test_not_available_readings_never_trigger_alarm(void)
{
    alarm_thresholds_t extreme = {
        .temp_min_c_x100 = SENSOR_TEMP_NA,
        .humidity_max_rh_x100 = SENSOR_HUMIDITY_NA,
        .gas_max_ohm = SENSOR_GAS_NA
    };
    sensor_reading_t all_na = {
        .temperature_c_x100 = SENSOR_TEMP_NA,
        .humidity_rh_x100 = SENSOR_HUMIDITY_NA,
        .gas_resistance_ohm = SENSOR_GAS_NA,
        .battery_mv = SENSOR_BATTERY_NA
    };

    alarm_decision_t d = alarm_evaluate(&all_na, &extreme);
    TEST_ASSERT_FALSE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, d.alarm_flags);

    /* Partial availability: only temperature is available and exceeds threshold. */
    sensor_reading_t temp_only = all_na;
    temp_only.temperature_c_x100 = (int16_t)(TEST_THRESHOLDS.temp_min_c_x100 + 500);
    d = alarm_evaluate(&temp_only, &TEST_THRESHOLDS);
    TEST_ASSERT_TRUE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_TEMP, d.alarm_flags);
}

static void test_default_sim_source_cycles_and_triggers_alarms(void)
{
    sensor_sim_t sim;
    sensor_sim_init_default(&sim);
    sensor_source_t src = sensor_sim_as_source(&sim);

    const bool expected_is_alarm[] = {
        false,
        true,
        true,
        true,
        true,
        false /* wraps back to sample 0 */
    };
    const uint8_t expected_flags[] = {
        ALARM_FLAG_NONE,
        ALARM_FLAG_GAS,
        ALARM_FLAG_TEMP,
        ALARM_FLAG_HUMIDITY,
        (uint8_t)(ALARM_FLAG_TEMP | ALARM_FLAG_HUMIDITY | ALARM_FLAG_GAS),
        ALARM_FLAG_NONE
    };

    for (size_t i = 0U; i < (sizeof(expected_is_alarm) / sizeof(expected_is_alarm[0])); ++i) {
        sensor_reading_t r;
        alarm_decision_t d;
        TEST_ASSERT_EQUAL_INT(SENSOR_OK, sensor_sample_and_evaluate(&src, &TEST_THRESHOLDS, &r, &d));
        TEST_ASSERT_EQUAL(expected_is_alarm[i], d.is_alarm);
        TEST_ASSERT_EQUAL_UINT8(expected_flags[i], d.alarm_flags);
    }
}

static void test_custom_sim_source_sequence_and_wrap(void)
{
    const sensor_reading_t custom[] = {
        { .temperature_c_x100 = 2000, .humidity_rh_x100 = 6000U, .gas_resistance_ohm = 80000U, .battery_mv = 3300U },
        { .temperature_c_x100 = 7000, .humidity_rh_x100 = 5000U, .gas_resistance_ohm = 80000U, .battery_mv = 3250U }
    };
    sensor_sim_t sim;
    TEST_ASSERT_EQUAL_INT(SENSOR_OK, sensor_sim_init(&sim, custom, 2U));

    sensor_source_t src = sensor_sim_as_source(&sim);
    sensor_reading_t r;

    TEST_ASSERT_EQUAL_INT(SENSOR_OK, sensor_read(&src, &r));
    TEST_ASSERT_EQUAL_INT16(2000, r.temperature_c_x100);

    TEST_ASSERT_EQUAL_INT(SENSOR_OK, sensor_read(&src, &r));
    TEST_ASSERT_EQUAL_INT16(7000, r.temperature_c_x100);

    /* Wrap around to index 0. */
    TEST_ASSERT_EQUAL_INT(SENSOR_OK, sensor_read(&src, &r));
    TEST_ASSERT_EQUAL_INT16(2000, r.temperature_c_x100);
}

static void test_read_failure_propagates(void)
{
    sensor_source_t failing = { .read = failing_sensor_read, .ctx = NULL };
    sensor_reading_t r;
    alarm_decision_t d;

    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_READ_FAILED, sensor_sample_and_evaluate(&failing, &TEST_THRESHOLDS, &r, &d));
}

static void test_invalid_arguments_handled_safely(void)
{
    sensor_reading_t r = {
        .temperature_c_x100 = 6000,
        .humidity_rh_x100 = 1000U,
        .gas_resistance_ohm = 5000U,
        .battery_mv = 3300U
    };
    alarm_decision_t d;

    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(NULL, &TEST_THRESHOLDS));
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, alarm_evaluate_flags(&r, NULL));

    d = alarm_evaluate(NULL, &TEST_THRESHOLDS);
    TEST_ASSERT_FALSE(d.is_alarm);
    TEST_ASSERT_EQUAL_UINT8(ALARM_FLAG_NONE, d.alarm_flags);

    sensor_source_t null_fn = { .read = NULL, .ctx = NULL };
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_read(NULL, &r));
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_read(&null_fn, &r));

    sensor_sim_t sim;
    sensor_sim_init_default(NULL);
    sensor_sim_init_default(&sim);
    sensor_source_t src = sensor_sim_as_source(&sim);
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_read(&src, NULL));

    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sample_and_evaluate(&src, NULL, &r, &d));
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sample_and_evaluate(&src, &TEST_THRESHOLDS, NULL, &d));
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sample_and_evaluate(&src, &TEST_THRESHOLDS, &r, NULL));
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sample_and_evaluate(NULL, &TEST_THRESHOLDS, &r, &d));

    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sim_init(NULL, &r, 1U));
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sim_init(&sim, NULL, 1U));
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_sim_init(&sim, &r, 0U));

    /* Uninitialized / empty simulated source returns invalid argument. */
    sensor_sim_t empty = { .samples = NULL, .count = 0U, .index = 0U };
    sensor_source_t empty_src = sensor_sim_as_source(&empty);
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_read(&empty_src, &r));

    sensor_source_t null_ctx_src = sensor_sim_as_source(NULL);
    TEST_ASSERT_EQUAL_INT(SENSOR_ERR_INVALID_ARG, sensor_read(&null_ctx_src, &r));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_default_thresholds_match_m1_config);
    RUN_TEST(test_frame_format_example_heartbeat);
    RUN_TEST(test_frame_format_example_gas_alarm);
    RUN_TEST(test_temperature_threshold_boundaries);
    RUN_TEST(test_humidity_threshold_boundaries);
    RUN_TEST(test_gas_threshold_boundaries);
    RUN_TEST(test_combined_alarm_flags_and_reserved_bits_zero);
    RUN_TEST(test_not_available_readings_never_trigger_alarm);
    RUN_TEST(test_default_sim_source_cycles_and_triggers_alarms);
    RUN_TEST(test_custom_sim_source_sequence_and_wrap);
    RUN_TEST(test_read_failure_propagates);
    RUN_TEST(test_invalid_arguments_handled_safely);
    return UNITY_END();
}
