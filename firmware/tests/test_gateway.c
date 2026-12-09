/* Host tests of the gateway serial lines (firmware/lib/gateway, docs/serial-protocol.md). */
#include <string.h>

#include "gateway/gateway.h"
#include "unity.h"

void setUp(void) {}
void tearDown(void) {}

/* The two example frames of docs/frame-format.md, used by the examples of docs/serial-protocol.md. */
static const uint8_t example_frame_1[] = {0x01, 0x00, 0x01, 0x01, 0x05, 0x00, 0x00, 0x00, 0x01, 0x00,
                                          0xb4, 0x0a, 0x94, 0x11, 0xa0, 0x86, 0x01, 0x00, 0xe4, 0x0c};
static const uint8_t example_frame_2[] = {0x01, 0x00, 0x01, 0x01, 0x06, 0x00, 0x00, 0x00, 0x02, 0x04,
                                          0xb5, 0x0a, 0x8a, 0x11, 0xe0, 0x2e, 0x00, 0x00, 0xe2, 0x0c};

static char line[GATEWAY_LINE_MAX];

static void assert_line(const char *expected, size_t length)
{
    TEST_ASSERT_EQUAL_STRING(expected, line);
    TEST_ASSERT_EQUAL_size_t(strlen(expected), length);
}

/* --- the example lines of docs/serial-protocol.md --- */

static void test_example_start_line(void)
{
    size_t n = gateway_line_start(line, sizeof line, "1a2b3c4");
    assert_line("# start role=gateway fw=1a2b3c4\n", n);
}

static void test_example_frame_line_1(void)
{
    size_t n = gateway_line_frame(line, sizeof line, -175, 25, GATEWAY_AUTH_NONE, example_frame_1,
                                  sizeof example_frame_1);
    assert_line("F,-87.5,6.25,none,01000101050000000100b40a9411a0860100e40c\n", n);
}

static void test_example_frame_line_2(void)
{
    size_t n = gateway_line_frame(line, sizeof line, -182, -10, GATEWAY_AUTH_NONE, example_frame_2,
                                  sizeof example_frame_2);
    assert_line("F,-91.0,-2.50,none,01000101060000000204b50a8a11e02e0000e20c\n", n);
}

static void test_example_crc_error_line(void)
{
    size_t n = gateway_line_crc_error(line, sizeof line, -236, -39);
    assert_line("# crc_error rssi=-118.0 snr=-9.75\n", n);
}

static void test_example_overflow_line(void)
{
    size_t n = gateway_line_overflow(line, sizeof line, 3U);
    assert_line("# overflow dropped=3\n", n);
}

static void test_radio_error_line(void)
{
    size_t n = gateway_line_radio_error(line, sizeof line);
    assert_line("# radio_error\n", n);
}

static void test_radio_error_line_that_does_not_fit_returns_zero(void)
{
    char small[15]; /* "# radio_error\n" needs 14 characters plus '\0': one byte short */
    memset(small, 'x', sizeof small);
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_radio_error(small, 14U));
    TEST_ASSERT_EQUAL_size_t(14U, gateway_line_radio_error(small, sizeof small));
    TEST_ASSERT_EQUAL_STRING("# radio_error\n", small);
}

/* --- numbers --- */

static void test_rssi_and_snr_near_zero_keep_their_sign(void)
{
    size_t n = gateway_line_crc_error(line, sizeof line, -1, -1);
    assert_line("# crc_error rssi=-0.5 snr=-0.25\n", n);
    n = gateway_line_crc_error(line, sizeof line, 0, 0);
    assert_line("# crc_error rssi=0.0 snr=0.00\n", n);
    n = gateway_line_crc_error(line, sizeof line, 1, 2);
    assert_line("# crc_error rssi=0.5 snr=0.50\n", n);
}

static void test_rssi_and_snr_limits(void)
{
    size_t n = gateway_line_crc_error(line, sizeof line, INT16_MIN, INT8_MIN);
    assert_line("# crc_error rssi=-16384.0 snr=-32.00\n", n);
    n = gateway_line_crc_error(line, sizeof line, INT16_MAX, INT8_MAX);
    assert_line("# crc_error rssi=16383.5 snr=31.75\n", n);
}

static void test_overflow_counter_limits(void)
{
    size_t n = gateway_line_overflow(line, sizeof line, 0U);
    assert_line("# overflow dropped=0\n", n);
    n = gateway_line_overflow(line, sizeof line, UINT32_MAX);
    assert_line("# overflow dropped=4294967295\n", n);
}

/* --- frame line --- */

static void test_every_auth_result(void)
{
    const uint8_t byte = 0xAB;
    size_t n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_OK, &byte, 1U);
    assert_line("F,-50.0,0.00,ok,ab\n", n);
    n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_BAD_TAG, &byte, 1U);
    assert_line("F,-50.0,0.00,bad_tag,ab\n", n);
    n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_REPLAY, &byte, 1U);
    assert_line("F,-50.0,0.00,replay,ab\n", n);
}

static void test_unknown_auth_result_is_rejected(void)
{
    const uint8_t byte = 0xAB;
    size_t n = gateway_line_frame(line, sizeof line, -100, 0, (gateway_auth_t)99, &byte, 1U);
    TEST_ASSERT_EQUAL_size_t(0U, n);
}

static void test_hex_is_lower_case_and_keeps_every_byte_value(void)
{
    const uint8_t bytes[] = {0x00, 0x0F, 0xF0, 0xFF, 0x9A};
    size_t n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_NONE, bytes, sizeof bytes);
    assert_line("F,-50.0,0.00,none,000ff0ff9a\n", n);
}

static void test_frame_of_any_length_is_sent(void)
{
    /* The gateway does not check the length; the logger decides whether the frame is valid. */
    size_t n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_NONE, NULL, 0U);
    assert_line("F,-50.0,0.00,none,\n", n);
}

static void test_largest_line_fits_into_line_max(void)
{
    uint8_t frame[GATEWAY_FRAME_MAX];
    memset(frame, 0xFF, sizeof frame);
    size_t n = gateway_line_frame(line, sizeof line, INT16_MIN, INT8_MIN, GATEWAY_AUTH_BAD_TAG, frame, sizeof frame);
    TEST_ASSERT_EQUAL_size_t(GATEWAY_LINE_MAX - 1U, n);
    TEST_ASSERT_EQUAL_CHAR('\n', line[n - 1U]);
    TEST_ASSERT_EQUAL_CHAR('\0', line[n]);
}

static void test_too_long_frame_is_rejected(void)
{
    uint8_t frame[GATEWAY_FRAME_MAX + 1U];
    memset(frame, 0, sizeof frame);
    size_t n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_NONE, frame, sizeof frame);
    TEST_ASSERT_EQUAL_size_t(0U, n);
}

static void test_missing_frame_bytes_are_rejected(void)
{
    size_t n = gateway_line_frame(line, sizeof line, -100, 0, GATEWAY_AUTH_NONE, NULL, 4U);
    TEST_ASSERT_EQUAL_size_t(0U, n);
}

/* --- buffer --- */

static void test_line_that_does_not_fit_returns_zero_and_empty_string(void)
{
    char small[20]; /* "# overflow dropped=" alone needs 19 characters, plus '\n' and '\0' */
    memset(small, 'x', sizeof small);
    size_t n = gateway_line_overflow(small, sizeof small, 3U);
    TEST_ASSERT_EQUAL_size_t(0U, n);
    TEST_ASSERT_EQUAL_STRING("", small);
}

static void test_line_that_exactly_fits(void)
{
    char exact[sizeof "# overflow dropped=3\n"];
    size_t n = gateway_line_overflow(exact, sizeof exact, 3U);
    TEST_ASSERT_EQUAL_STRING("# overflow dropped=3\n", exact);
    TEST_ASSERT_EQUAL_size_t(sizeof exact - 1U, n);
}

static void test_missing_buffer_is_rejected(void)
{
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_overflow(NULL, 64U, 3U));
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_overflow(line, 0U, 3U));
}

/* --- start line --- */

static void test_invalid_firmware_version_is_rejected(void)
{
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_start(line, sizeof line, NULL));
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_start(line, sizeof line, ""));
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_start(line, sizeof line, "1a2b 3c4"));
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_start(line, sizeof line, "1a2b\n3c4"));
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_start(line, sizeof line, "1a2b,3c4"));
}

static void test_firmware_version_length_limit(void)
{
    char version[GATEWAY_FW_VERSION_MAX + 2U];
    memset(version, 'a', GATEWAY_FW_VERSION_MAX);
    version[GATEWAY_FW_VERSION_MAX] = '\0';
    TEST_ASSERT_NOT_EQUAL(0U, gateway_line_start(line, sizeof line, version));

    version[GATEWAY_FW_VERSION_MAX] = 'a';
    version[GATEWAY_FW_VERSION_MAX + 1U] = '\0';
    TEST_ASSERT_EQUAL_size_t(0U, gateway_line_start(line, sizeof line, version));
}

static void test_firmware_version_with_dirty_suffix(void)
{
    size_t n = gateway_line_start(line, sizeof line, "1a2b3c4-dirty");
    assert_line("# start role=gateway fw=1a2b3c4-dirty\n", n);
    n = gateway_line_start(line, sizeof line, "v1.2_RC-3");
    assert_line("# start role=gateway fw=v1.2_RC-3\n", n);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_example_start_line);
    RUN_TEST(test_example_frame_line_1);
    RUN_TEST(test_example_frame_line_2);
    RUN_TEST(test_example_crc_error_line);
    RUN_TEST(test_example_overflow_line);
    RUN_TEST(test_radio_error_line);
    RUN_TEST(test_radio_error_line_that_does_not_fit_returns_zero);
    RUN_TEST(test_rssi_and_snr_near_zero_keep_their_sign);
    RUN_TEST(test_rssi_and_snr_limits);
    RUN_TEST(test_overflow_counter_limits);
    RUN_TEST(test_every_auth_result);
    RUN_TEST(test_unknown_auth_result_is_rejected);
    RUN_TEST(test_hex_is_lower_case_and_keeps_every_byte_value);
    RUN_TEST(test_frame_of_any_length_is_sent);
    RUN_TEST(test_largest_line_fits_into_line_max);
    RUN_TEST(test_too_long_frame_is_rejected);
    RUN_TEST(test_missing_frame_bytes_are_rejected);
    RUN_TEST(test_line_that_does_not_fit_returns_zero_and_empty_string);
    RUN_TEST(test_line_that_exactly_fits);
    RUN_TEST(test_missing_buffer_is_rejected);
    RUN_TEST(test_invalid_firmware_version_is_rejected);
    RUN_TEST(test_firmware_version_length_limit);
    RUN_TEST(test_firmware_version_with_dirty_suffix);
    return UNITY_END();
}
