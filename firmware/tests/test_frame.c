/* Host tests of the frame encoding (firmware/lib/frame, docs/frame-format.md). */
#include <string.h>

#include "frame/frame.h"
#include "sensors/sensors.h"
#include "unity.h"

void setUp(void) {}
void tearDown(void) {}

/*
 * The two example frames of docs/frame-format.md. The logger tests decode the same bytes
 * (gateway-logger/tests/test_frame_codec.py), so the firmware and the logger agree on the format.
 */
static const uint8_t example_frame_1[] = {0x01, 0x00, 0x01, 0x01, 0x05, 0x00, 0x00, 0x00, 0x01, 0x00,
                                          0xb4, 0x0a, 0x94, 0x11, 0xa0, 0x86, 0x01, 0x00, 0xe4, 0x0c};
static const uint8_t example_frame_2[] = {0x01, 0x00, 0x01, 0x01, 0x06, 0x00, 0x00, 0x00, 0x02, 0x04,
                                          0xb5, 0x0a, 0x8a, 0x11, 0xe0, 0x2e, 0x00, 0x00, 0xe2, 0x0c};

/* One byte more than a frame, to see that nothing is written after it. */
static uint8_t buf[FRAME_LEN_NO_TAG + 1U];

/* Heartbeat of the first example: node 1, hop count 1, epoch 1, counter 5, 27.40 degC, 45.00 %RH, 100000 ohm, 3300 mV. */
static frame_t example_heartbeat(void)
{
    frame_t f = {
        .node_id = 1U,
        .hop_count = 1U,
        .epoch_low = 1U,
        .counter = 5U,
        .msg_type = FRAME_MSG_HEARTBEAT,
        .alarm_flags = ALARM_FLAG_NONE,
        .temperature_c_x100 = 2740,
        .humidity_rh_x100 = 4500U,
        .gas_resistance_ohm = 100000U,
        .battery_mv = 3300U,
    };
    return f;
}

static void assert_rejected(const frame_t *f)
{
    uint8_t untouched[sizeof buf];
    memset(buf, 0xAA, sizeof buf);
    memset(untouched, 0xAA, sizeof untouched);
    TEST_ASSERT_EQUAL_size_t(0U, frame_encode(buf, sizeof buf, f));
    TEST_ASSERT_EQUAL_HEX8_ARRAY(untouched, buf, sizeof buf);
}

/* --- the examples of docs/frame-format.md --- */

static void test_example_heartbeat(void)
{
    frame_t f = example_heartbeat();
    memset(buf, 0xAA, sizeof buf);
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    TEST_ASSERT_EQUAL_HEX8_ARRAY(example_frame_1, buf, sizeof example_frame_1);
    TEST_ASSERT_EQUAL_HEX8(0xAA, buf[FRAME_LEN_NO_TAG]);
}

static void test_example_alarm_with_gas_flag(void)
{
    frame_t f = {
        .node_id = 1U,
        .hop_count = 1U,
        .epoch_low = 1U,
        .counter = 6U,
        .msg_type = FRAME_MSG_ALARM,
        .alarm_flags = ALARM_FLAG_GAS,
        .temperature_c_x100 = 2741,
        .humidity_rh_x100 = 4490U,
        .gas_resistance_ohm = 12000U,
        .battery_mv = 3298U,
    };
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    TEST_ASSERT_EQUAL_HEX8_ARRAY(example_frame_2, buf, sizeof example_frame_2);
}

/* --- byte order and value ranges --- */

static void test_multi_byte_fields_are_little_endian(void)
{
    frame_t f = example_heartbeat();
    f.node_id = 0x1234U;
    f.counter = 0x89ABCDEFU;
    f.humidity_rh_x100 = 0x5678U;
    f.gas_resistance_ohm = 0x01020304U;
    f.battery_mv = 0x0E0FU;
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    const uint8_t node_id[] = {0x34, 0x12};
    const uint8_t counter[] = {0xEF, 0xCD, 0xAB, 0x89};
    const uint8_t humidity[] = {0x78, 0x56};
    const uint8_t gas[] = {0x04, 0x03, 0x02, 0x01};
    const uint8_t battery[] = {0x0F, 0x0E};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(node_id, &buf[0], 2);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(counter, &buf[4], 4);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(humidity, &buf[12], 2);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(gas, &buf[14], 4);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(battery, &buf[18], 2);
}

static void test_negative_temperature_is_twos_complement(void)
{
    frame_t f = example_heartbeat();
    f.temperature_c_x100 = -1; /* -0.01 degC */
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    TEST_ASSERT_EQUAL_HEX8(0xFF, buf[10]);
    TEST_ASSERT_EQUAL_HEX8(0xFF, buf[11]);

    f.temperature_c_x100 = -1050; /* -10.50 degC = 0xFBE6 */
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    TEST_ASSERT_EQUAL_HEX8(0xE6, buf[10]);
    TEST_ASSERT_EQUAL_HEX8(0xFB, buf[11]);
}

static void test_not_available_values(void)
{
    frame_t f = example_heartbeat();
    f.temperature_c_x100 = SENSOR_TEMP_NA;
    f.humidity_rh_x100 = SENSOR_HUMIDITY_NA;
    f.gas_resistance_ohm = SENSOR_GAS_NA;
    f.battery_mv = SENSOR_BATTERY_NA;
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    const uint8_t readings[] = {0x00, 0x80, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(readings, &buf[10], sizeof readings);
}

static void test_largest_values_of_the_header(void)
{
    frame_t f = example_heartbeat();
    f.node_id = UINT16_MAX;
    f.hop_count = UINT8_MAX;
    f.epoch_low = UINT8_MAX;
    f.counter = UINT32_MAX;
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    const uint8_t header[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(header, buf, sizeof header);
}

static void test_all_valid_alarm_flags(void)
{
    frame_t f = example_heartbeat();
    f.msg_type = FRAME_MSG_ALARM;
    f.alarm_flags = (uint8_t)(ALARM_FLAG_TEMP | ALARM_FLAG_HUMIDITY | ALARM_FLAG_GAS);
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    TEST_ASSERT_EQUAL_HEX8(0x02, buf[8]);
    TEST_ASSERT_EQUAL_HEX8(0x07, buf[9]);
}

static void test_heartbeat_may_carry_alarm_flags(void)
{
    /* docs/frame-format.md: a flag is set in both message types, e.g. low humidity alone in a heartbeat. */
    frame_t f = example_heartbeat();
    f.alarm_flags = ALARM_FLAG_HUMIDITY;
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(buf, sizeof buf, &f));
    TEST_ASSERT_EQUAL_HEX8(0x01, buf[8]);
    TEST_ASSERT_EQUAL_HEX8(0x02, buf[9]);
}

static void test_buffer_of_exactly_one_frame(void)
{
    uint8_t exact[FRAME_LEN_NO_TAG];
    frame_t f = example_heartbeat();
    TEST_ASSERT_EQUAL_size_t(FRAME_LEN_NO_TAG, frame_encode(exact, sizeof exact, &f));
    TEST_ASSERT_EQUAL_HEX8_ARRAY(example_frame_1, exact, sizeof exact);
}

/* --- frames that the receiver would reject are not encoded --- */

static void test_reserved_message_types_are_rejected(void)
{
    const uint8_t reserved[] = {0U, 3U, 128U, 255U};
    for (size_t i = 0; i < sizeof reserved; i++) {
        frame_t f = example_heartbeat();
        f.msg_type = reserved[i];
        assert_rejected(&f);
    }
}

static void test_alarm_flag_bits_3_to_7_are_rejected(void)
{
    for (unsigned bit = 3U; bit < 8U; bit++) {
        frame_t f = example_heartbeat();
        f.alarm_flags = (uint8_t)(1U << bit);
        assert_rejected(&f);
    }
}

static void test_hop_count_zero_is_rejected(void)
{
    frame_t f = example_heartbeat();
    f.hop_count = 0U;
    assert_rejected(&f);
}

static void test_small_buffer_is_rejected(void)
{
    frame_t f = example_heartbeat();
    memset(buf, 0xAA, sizeof buf);
    TEST_ASSERT_EQUAL_size_t(0U, frame_encode(buf, FRAME_LEN_NO_TAG - 1U, &f));
    TEST_ASSERT_EQUAL_HEX8(0xAA, buf[0]);
    TEST_ASSERT_EQUAL_size_t(0U, frame_encode(buf, 0U, &f));
}

static void test_missing_arguments_are_rejected(void)
{
    frame_t f = example_heartbeat();
    TEST_ASSERT_EQUAL_size_t(0U, frame_encode(NULL, sizeof buf, &f));
    TEST_ASSERT_EQUAL_size_t(0U, frame_encode(buf, sizeof buf, NULL));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_example_heartbeat);
    RUN_TEST(test_example_alarm_with_gas_flag);
    RUN_TEST(test_multi_byte_fields_are_little_endian);
    RUN_TEST(test_negative_temperature_is_twos_complement);
    RUN_TEST(test_not_available_values);
    RUN_TEST(test_largest_values_of_the_header);
    RUN_TEST(test_all_valid_alarm_flags);
    RUN_TEST(test_heartbeat_may_carry_alarm_flags);
    RUN_TEST(test_buffer_of_exactly_one_frame);
    RUN_TEST(test_reserved_message_types_are_rejected);
    RUN_TEST(test_alarm_flag_bits_3_to_7_are_rejected);
    RUN_TEST(test_hop_count_zero_is_rejected);
    RUN_TEST(test_small_buffer_is_rejected);
    RUN_TEST(test_missing_arguments_are_rejected);
    return UNITY_END();
}
