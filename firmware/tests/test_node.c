/* Host tests of the node loop (firmware/lib/node), with a simulated clock. */
#include <string.h>

#include "node/node.h"
#include "unity.h"

void setUp(void) {}
void tearDown(void) {}

#define NODE_ID 7U

/* 27.40 degC, 45.00 %RH, 100000 ohm, 3300 mV: no flag at the default thresholds. */
static const sensor_reading_t normal = {2740, 4500U, 100000U, 3300U};

static node_t node;
static uint8_t frames[NODE_FRAMES_PER_STEP_MAX][FRAME_LEN_NO_TAG];

/* Decoded fields of an encoded frame, to check them one by one. */
typedef struct {
    uint16_t node_id;
    uint8_t hop_count;
    uint8_t epoch;
    uint32_t counter;
    uint8_t msg_type;
    uint8_t flags;
    int16_t temperature;
    uint16_t humidity;
    uint32_t gas;
    uint16_t battery;
} decoded_t;

static uint32_t u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint16_t u16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (p[1] << 8));
}

static decoded_t decode(const uint8_t *f)
{
    decoded_t d = {u16(&f[0]), f[2], f[3], u32(&f[4]), f[8], f[9], (int16_t)u16(&f[10]), u16(&f[12]), u32(&f[14]),
                   u16(&f[18])};
    return d;
}

static void start(void)
{
    node_config_t config = node_config_default(NODE_ID);
    TEST_ASSERT_TRUE(node_init(&node, &config));
}

static size_t step(uint32_t now_s, const sensor_reading_t *reading)
{
    return node_step(&node, now_s, reading, frames, NODE_FRAMES_PER_STEP_MAX);
}

/* Runs the node every NODE_SAMPLE_INTERVAL_S from first_s to last_s and returns the number of frames of msg_type. */
static unsigned count(uint32_t first_s, uint32_t last_s, const sensor_reading_t *reading, uint8_t msg_type)
{
    unsigned found = 0U;
    for (uint32_t t = first_s; t <= last_s; t += NODE_SAMPLE_INTERVAL_S) {
        size_t n = step(t, reading);
        for (size_t i = 0; i < n; i++) {
            found += (decode(frames[i]).msg_type == msg_type) ? 1U : 0U;
        }
    }
    return found;
}

/* --- start-up and heartbeats --- */

static void test_first_step_sends_a_heartbeat(void)
{
    start();
    TEST_ASSERT_EQUAL_size_t(1U, step(1000U, &normal));
    decoded_t d = decode(frames[0]);
    TEST_ASSERT_EQUAL_UINT16(NODE_ID, d.node_id);
    TEST_ASSERT_EQUAL_UINT8(1U, d.hop_count);
    TEST_ASSERT_EQUAL_UINT8(1U, d.epoch);
    TEST_ASSERT_EQUAL_UINT32(0U, d.counter);
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_HEARTBEAT, d.msg_type);
    TEST_ASSERT_EQUAL_HEX8(ALARM_FLAG_NONE, d.flags);
    TEST_ASSERT_EQUAL_INT16(2740, d.temperature);
    TEST_ASSERT_EQUAL_UINT16(4500U, d.humidity);
    TEST_ASSERT_EQUAL_UINT32(100000U, d.gas);
    TEST_ASSERT_EQUAL_UINT16(3300U, d.battery);
}

static void test_quiet_hour_sends_only_the_hourly_heartbeat(void)
{
    start();
    TEST_ASSERT_EQUAL_size_t(1U, step(0U, &normal));
    for (uint32_t t = 60U; t < 3600U; t += 60U) {
        TEST_ASSERT_EQUAL_size_t(0U, step(t, &normal));
    }
    TEST_ASSERT_EQUAL_size_t(1U, step(3600U, &normal));
    decoded_t d = decode(frames[0]);
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_HEARTBEAT, d.msg_type);
    TEST_ASSERT_EQUAL_UINT32(1U, d.counter);
}

static void test_one_heartbeat_per_hour_over_a_day(void)
{
    start();
    TEST_ASSERT_EQUAL_UINT(24U, count(0U, 24U * 3600U - 60U, &normal, FRAME_MSG_HEARTBEAT));
}

static void test_heartbeat_schedule_keeps_its_phase_after_a_late_wake_up(void)
{
    start();
    (void)step(0U, &normal);
    TEST_ASSERT_EQUAL_size_t(1U, step(3605U, &normal)); /* 5 s late */
    TEST_ASSERT_EQUAL_size_t(0U, step(7199U, &normal));
    TEST_ASSERT_EQUAL_size_t(1U, step(7200U, &normal)); /* still on the hour, not at 7205 */
}

static void test_missed_heartbeats_are_not_sent_twice(void)
{
    start();
    (void)step(0U, &normal);
    TEST_ASSERT_EQUAL_size_t(1U, step(3U * 3600U + 10U, &normal)); /* three hours missed: one heartbeat */
    TEST_ASSERT_EQUAL_size_t(0U, step(3U * 3600U + 70U, &normal));
    TEST_ASSERT_EQUAL_size_t(1U, step(4U * 3600U, &normal));
}

static void test_clock_wrap_is_harmless(void)
{
    start();
    (void)step(UINT32_MAX - 59U, &normal);
    for (uint32_t i = 1U; i < 60U; i++) {
        TEST_ASSERT_EQUAL_size_t(0U, step(UINT32_MAX - 59U + i * 60U, &normal));
    }
    TEST_ASSERT_EQUAL_size_t(1U, step(UINT32_MAX - 59U + 3600U, &normal));
}

/* --- alarms --- */

static void test_temperature_alarm_starts_lasts_and_ends(void)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000; /* 60.00 degC > 55.00 */
    start();
    (void)step(0U, &normal);

    TEST_ASSERT_EQUAL_size_t(1U, step(60U, &hot));
    decoded_t d = decode(frames[0]);
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_ALARM, d.msg_type);
    TEST_ASSERT_EQUAL_HEX8(ALARM_FLAG_TEMP, d.flags);
    TEST_ASSERT_EQUAL_INT16(6000, d.temperature);
    TEST_ASSERT_EQUAL_UINT32(1U, d.counter);

    TEST_ASSERT_EQUAL_size_t(1U, step(120U, &hot)); /* repeated while it lasts */
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_ALARM, decode(frames[0]).msg_type);
    TEST_ASSERT_EQUAL_size_t(0U, step(180U, &normal)); /* ended */
}

static void test_alarm_is_not_repeated_faster_than_the_minimum_interval(void)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000;
    start();
    (void)step(0U, &normal);
    TEST_ASSERT_EQUAL_size_t(1U, step(60U, &hot));
    TEST_ASSERT_EQUAL_size_t(0U, step(90U, &hot)); /* early extra wake-up */
    TEST_ASSERT_EQUAL_size_t(0U, step(100U, &normal));
    TEST_ASSERT_EQUAL_size_t(0U, step(110U, &hot)); /* new alarm, but only 50 s after the last one */
    TEST_ASSERT_EQUAL_size_t(1U, step(120U, &hot));
}

/*
 * Starts the node at 0 s with a normal reading, then wakes it every period_s until end_s with a reading that is beyond
 * the temperature threshold while hot_from_s <= t < hot_to_s. Returns the number of alarm frames.
 */
static unsigned alarms_with_wake_ups(uint32_t period_s, uint32_t end_s, uint32_t hot_from_s, uint32_t hot_to_s)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000;
    start();
    (void)step(0U, &normal);
    unsigned alarms = 0U;
    for (uint32_t t = period_s; t <= end_s; t += period_s) {
        size_t n = step(t, (t >= hot_from_s && t < hot_to_s) ? &hot : &normal);
        for (size_t i = 0; i < n; i++) {
            alarms += (decode(frames[i]).msg_type == FRAME_MSG_ALARM) ? 1U : 0U;
        }
    }
    return alarms;
}

static void test_alarm_with_slightly_fast_wake_ups(void)
{
    /* A wake-up timer that runs slightly fast must not skip every second alarm (review of #36). */
    unsigned exact = alarms_with_wake_ups(60U, 800U, 100U, 700U);
    unsigned fast = alarms_with_wake_ups(59U, 800U, 100U, 700U);
    TEST_ASSERT_EQUAL_UINT(10U, exact);
    TEST_ASSERT_TRUE_MESSAGE(fast + 1U >= exact, "59 s wake-ups lose alarms");
    TEST_ASSERT_TRUE(fast <= exact + 1U);
}

static void test_alarm_with_slow_wake_ups(void)
{
    /* Wake-ups 61 s apart: every wake-up during the alarm sends one (122, 183, ..., 671 s: 10 wake-ups). */
    TEST_ASSERT_EQUAL_UINT(10U, alarms_with_wake_ups(61U, 800U, 100U, 700U));
}

static void test_alarm_rate_with_frequent_wake_ups(void)
{
    /* Wake-ups every 10 s during an alarm from 10 s to 610 s: still one alarm per minimum interval. */
    unsigned alarms = alarms_with_wake_ups(10U, 700U, 10U, 611U);
    TEST_ASSERT_EQUAL_UINT(11U, alarms); /* 10, 70, ..., 610 s */
}

static void test_new_alarm_after_a_pause_starts_a_new_schedule(void)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000;
    start();
    (void)step(0U, &normal);
    TEST_ASSERT_EQUAL_size_t(1U, step(60U, &hot));
    TEST_ASSERT_EQUAL_size_t(0U, step(120U, &normal)); /* alarm over */
    TEST_ASSERT_EQUAL_size_t(0U, step(500U, &normal));
    TEST_ASSERT_EQUAL_size_t(1U, step(1000U, &hot)); /* a new alarm is sent at once */
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_ALARM, decode(frames[0]).msg_type);
    TEST_ASSERT_EQUAL_size_t(0U, step(1030U, &hot));
    TEST_ASSERT_EQUAL_size_t(0U, step(1059U, &hot)); /* schedule starts at 1000 s, not at the old phase */
    TEST_ASSERT_EQUAL_size_t(1U, step(1060U, &hot));
}

static void test_low_humidity_alone_sets_its_flag_but_makes_no_alarm(void)
{
    sensor_reading_t dry = normal;
    dry.humidity_rh_x100 = 1500U; /* 15.00 %RH < 20.00 */
    start();
    TEST_ASSERT_EQUAL_size_t(1U, step(0U, &dry));
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_HEARTBEAT, decode(frames[0]).msg_type);
    TEST_ASSERT_EQUAL_HEX8(ALARM_FLAG_HUMIDITY, decode(frames[0]).flags);
    TEST_ASSERT_EQUAL_UINT(0U, count(60U, 3540U, &dry, FRAME_MSG_ALARM));
    TEST_ASSERT_EQUAL_size_t(1U, step(3600U, &dry));
    TEST_ASSERT_EQUAL_HEX8(ALARM_FLAG_HUMIDITY, decode(frames[0]).flags);
}

static void test_alarm_frame_carries_the_humidity_flag_too(void)
{
    sensor_reading_t hot_dry = normal;
    hot_dry.temperature_c_x100 = 6000;
    hot_dry.humidity_rh_x100 = 1500U;
    start();
    (void)step(0U, &normal);
    TEST_ASSERT_EQUAL_size_t(1U, step(60U, &hot_dry));
    TEST_ASSERT_EQUAL_HEX8((uint8_t)(ALARM_FLAG_TEMP | ALARM_FLAG_HUMIDITY), decode(frames[0]).flags);
}

static void test_alarm_and_heartbeat_together_alarm_first(void)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000;
    start();
    TEST_ASSERT_EQUAL_size_t(2U, step(0U, &hot));
    decoded_t alarm = decode(frames[0]);
    decoded_t heartbeat = decode(frames[1]);
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_ALARM, alarm.msg_type);
    TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_HEARTBEAT, heartbeat.msg_type);
    TEST_ASSERT_EQUAL_UINT32(0U, alarm.counter);
    TEST_ASSERT_EQUAL_UINT32(1U, heartbeat.counter);
    TEST_ASSERT_EQUAL_HEX8(ALARM_FLAG_TEMP, heartbeat.flags);
}

/* --- gas only every NODE_GAS_INTERVAL_S (D15) --- */

static void test_gas_is_taken_only_every_gas_interval(void)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000; /* an alarm every minute shows the gas value of every step */
    start();
    for (uint32_t t = 0U; t < 600U; t += 60U) {
        hot.gas_resistance_ohm = 100000U + t; /* a new value in every reading */
        TEST_ASSERT_TRUE(step(t, &hot) >= 1U);
        uint32_t expected = 100000U + (t / 300U) * 300U; /* measured at 0 s and 300 s */
        TEST_ASSERT_EQUAL_UINT32(expected, decode(frames[0]).gas);
    }
}

static void test_gas_alarm_lasts_between_gas_measurements(void)
{
    sensor_reading_t smoke = normal;
    smoke.gas_resistance_ohm = 12000U; /* < 20000 */
    start();
    (void)step(0U, &normal);
    TEST_ASSERT_EQUAL_size_t(0U, step(240U, &smoke)); /* gas not measured yet */
    for (uint32_t t = 300U; t < 600U; t += 60U) {
        /* measured at 300 s; the readings at 360-540 s carry a normal gas value that is not taken */
        TEST_ASSERT_EQUAL_size_t(1U, step(t, (t == 300U) ? &smoke : &normal));
        decoded_t d = decode(frames[0]);
        TEST_ASSERT_EQUAL_UINT8(FRAME_MSG_ALARM, d.msg_type);
        TEST_ASSERT_EQUAL_HEX8(ALARM_FLAG_GAS, d.flags);
        TEST_ASSERT_EQUAL_UINT32(12000U, d.gas);
    }
    TEST_ASSERT_EQUAL_size_t(0U, step(600U, &normal)); /* next measurement: gas is normal again */
}

static void test_gas_not_available_makes_no_alarm(void)
{
    sensor_reading_t no_gas = normal;
    no_gas.gas_resistance_ohm = SENSOR_GAS_NA;
    start();
    TEST_ASSERT_EQUAL_size_t(1U, step(0U, &no_gas));
    TEST_ASSERT_EQUAL_UINT32(SENSOR_GAS_NA, decode(frames[0]).gas);
    TEST_ASSERT_EQUAL_UINT(0U, count(60U, 3600U, &no_gas, FRAME_MSG_ALARM));
}

/* --- counter --- */

static void test_counter_increases_by_one_per_frame(void)
{
    sensor_reading_t hot = normal;
    hot.temperature_c_x100 = 6000;
    start();
    uint32_t expected = 0U;
    for (uint32_t t = 0U; t <= 2U * 3600U; t += 60U) {
        size_t n = step(t, (t % 600U < 300U) ? &hot : &normal);
        for (size_t i = 0; i < n; i++) {
            TEST_ASSERT_EQUAL_UINT32(expected, decode(frames[i]).counter);
            expected++;
        }
    }
    TEST_ASSERT_TRUE(expected > 3U);
}

/* --- configuration and arguments --- */

static void test_shorter_intervals_for_bench_tests(void)
{
    node_config_t config = node_config_default(NODE_ID);
    config.heartbeat_interval_s = 120U;
    TEST_ASSERT_TRUE(node_init(&node, &config));
    TEST_ASSERT_EQUAL_UINT(5U, count(0U, 540U, &normal, FRAME_MSG_HEARTBEAT));
}

static void test_default_configuration(void)
{
    node_config_t config = node_config_default(NODE_ID);
    TEST_ASSERT_EQUAL_UINT16(NODE_ID, config.node_id);
    TEST_ASSERT_EQUAL_UINT32(300U, config.gas_interval_s);
    TEST_ASSERT_EQUAL_UINT32(3600U, config.heartbeat_interval_s);
    TEST_ASSERT_EQUAL_UINT32(60U, config.alarm_min_interval_s);
    TEST_ASSERT_EQUAL_INT16(ALARM_DEFAULT_TEMP_C_X100, config.thresholds.temp_min_c_x100);
}

static void test_invalid_configuration_is_rejected(void)
{
    node_config_t config = node_config_default(NODE_ID);
    TEST_ASSERT_FALSE(node_init(NULL, &config));
    TEST_ASSERT_FALSE(node_init(&node, NULL));
    config.gas_interval_s = 0U;
    TEST_ASSERT_FALSE(node_init(&node, &config));
    config = node_config_default(NODE_ID);
    config.heartbeat_interval_s = 0x80000000U;
    TEST_ASSERT_FALSE(node_init(&node, &config));
    config = node_config_default(NODE_ID);
    config.alarm_min_interval_s = 0U;
    TEST_ASSERT_FALSE(node_init(&node, &config));
}

static void test_invalid_step_arguments_change_nothing(void)
{
    start();
    TEST_ASSERT_EQUAL_size_t(0U, node_step(NULL, 0U, &normal, frames, NODE_FRAMES_PER_STEP_MAX));
    TEST_ASSERT_EQUAL_size_t(0U, node_step(&node, 0U, NULL, frames, NODE_FRAMES_PER_STEP_MAX));
    TEST_ASSERT_EQUAL_size_t(0U, node_step(&node, 0U, &normal, NULL, NODE_FRAMES_PER_STEP_MAX));
    TEST_ASSERT_EQUAL_size_t(0U, node_step(&node, 0U, &normal, frames, NODE_FRAMES_PER_STEP_MAX - 1U));
    TEST_ASSERT_EQUAL_size_t(1U, step(0U, &normal)); /* still the first step */
    TEST_ASSERT_EQUAL_UINT32(0U, decode(frames[0]).counter);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_first_step_sends_a_heartbeat);
    RUN_TEST(test_quiet_hour_sends_only_the_hourly_heartbeat);
    RUN_TEST(test_one_heartbeat_per_hour_over_a_day);
    RUN_TEST(test_heartbeat_schedule_keeps_its_phase_after_a_late_wake_up);
    RUN_TEST(test_missed_heartbeats_are_not_sent_twice);
    RUN_TEST(test_clock_wrap_is_harmless);
    RUN_TEST(test_temperature_alarm_starts_lasts_and_ends);
    RUN_TEST(test_alarm_is_not_repeated_faster_than_the_minimum_interval);
    RUN_TEST(test_alarm_with_slightly_fast_wake_ups);
    RUN_TEST(test_alarm_with_slow_wake_ups);
    RUN_TEST(test_alarm_rate_with_frequent_wake_ups);
    RUN_TEST(test_new_alarm_after_a_pause_starts_a_new_schedule);
    RUN_TEST(test_low_humidity_alone_sets_its_flag_but_makes_no_alarm);
    RUN_TEST(test_alarm_frame_carries_the_humidity_flag_too);
    RUN_TEST(test_alarm_and_heartbeat_together_alarm_first);
    RUN_TEST(test_gas_is_taken_only_every_gas_interval);
    RUN_TEST(test_gas_alarm_lasts_between_gas_measurements);
    RUN_TEST(test_gas_not_available_makes_no_alarm);
    RUN_TEST(test_counter_increases_by_one_per_frame);
    RUN_TEST(test_shorter_intervals_for_bench_tests);
    RUN_TEST(test_default_configuration);
    RUN_TEST(test_invalid_configuration_is_rejected);
    RUN_TEST(test_invalid_step_arguments_change_nothing);
    return UNITY_END();
}
