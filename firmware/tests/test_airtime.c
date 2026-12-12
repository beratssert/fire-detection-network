/* Host tests of the LoRa time-on-air calculation (firmware/lib/airtime). */
#include "airtime/airtime.h"
#include "unity.h"

void setUp(void) {}
void tearDown(void) {}

/* D13 settings with another spreading factor, LDRO as recommended. */
static lora_params_t d13_with_sf(uint8_t sf)
{
    lora_params_t p = lora_params_d13();
    p.sf = sf;
    p.ldro = airtime_ldro_needed(sf, p.bandwidth_hz);
    return p;
}

/* --- the D13 settings --- */

static void test_d13_settings(void)
{
    lora_params_t p = lora_params_d13();
    TEST_ASSERT_EQUAL_UINT8(7U, p.sf);
    TEST_ASSERT_EQUAL_UINT32(125000U, p.bandwidth_hz);
    TEST_ASSERT_EQUAL_UINT8(1U, p.coding_rate);
    TEST_ASSERT_EQUAL_UINT16(8U, p.preamble_symbols);
    TEST_ASSERT_TRUE(p.explicit_header);
    TEST_ASSERT_TRUE(p.crc_on);
    TEST_ASSERT_FALSE(p.ldro);
    /* the rest of D13, so that it has one definition (review of #40) */
    TEST_ASSERT_EQUAL_UINT32(868100000U, p.frequency_hz);
    TEST_ASSERT_EQUAL_HEX8(0x12, p.sync_word);
    TEST_ASSERT_EQUAL_INT8(14, p.tx_power_dbm);
}

static void test_frequency_sync_word_and_power_do_not_change_the_airtime(void)
{
    lora_params_t p = lora_params_d13();
    p.frequency_hz = 433920000U;
    p.sync_word = 0x34;
    p.tx_power_dbm = 22;
    TEST_ASSERT_EQUAL_UINT32(56576U, airtime_us(&p, 20U));
}

/* --- the values of docs/frame-format.md (Airtime) --- */

static void test_frame_without_tag_sf7(void)
{
    lora_params_t p = lora_params_d13();
    TEST_ASSERT_EQUAL_UINT32(56576U, airtime_us(&p, 20U)); /* 56.6 ms */
}

static void test_frame_with_tag_sf7(void)
{
    lora_params_t p = lora_params_d13();
    TEST_ASSERT_EQUAL_UINT32(66816U, airtime_us(&p, 28U)); /* 66.8 ms */
}

static void test_sf11_before_and_after_the_hop_count_byte(void)
{
    lora_params_t p = d13_with_sf(11U);
    TEST_ASSERT_TRUE(p.ldro);
    TEST_ASSERT_EQUAL_UINT32(823296U, airtime_us(&p, 27U)); /* 823.3 ms */
    TEST_ASSERT_EQUAL_UINT32(905216U, airtime_us(&p, 28U)); /* 905.2 ms */
}

/* --- the values of the preliminary model (poster/results/security.csv) --- */

static void test_preliminary_model_values(void)
{
    static const struct {
        uint8_t sf;
        uint8_t len;
        uint32_t us;
    } cases[] = {
        {7U, 19U, 51456U},  {7U, 23U, 61696U},    {7U, 35U, 77056U},
        {10U, 19U, 329728U}, {10U, 35U, 493568U}, {12U, 19U, 1318912U},
        {12U, 35U, 1810432U},
    };
    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        lora_params_t p = d13_with_sf(cases[i].sf);
        TEST_ASSERT_EQUAL_UINT32(cases[i].us, airtime_us(&p, cases[i].len));
    }
}

/* --- every setting changes the result as the formula says --- */

static void test_other_bandwidths(void)
{
    lora_params_t p = lora_params_d13();
    p.bandwidth_hz = 500000U;
    TEST_ASSERT_EQUAL_UINT32(14144U, airtime_us(&p, 20U));
    p = d13_with_sf(12U);
    p.bandwidth_hz = 250000U;
    p.ldro = airtime_ldro_needed(12U, 250000U);
    TEST_ASSERT_TRUE(p.ldro);
    TEST_ASSERT_EQUAL_UINT32(659456U, airtime_us(&p, 20U));
}

static void test_coding_rate_preamble_crc_and_header(void)
{
    lora_params_t p = lora_params_d13();
    p.coding_rate = 4U; /* 4/8 */
    TEST_ASSERT_EQUAL_UINT32(78080U, airtime_us(&p, 20U));
    p = lora_params_d13();
    p.preamble_symbols = 16U;
    TEST_ASSERT_EQUAL_UINT32(64768U, airtime_us(&p, 20U));
    p = lora_params_d13();
    p.crc_on = false;
    TEST_ASSERT_EQUAL_UINT32(51456U, airtime_us(&p, 20U));
    p = lora_params_d13();
    p.explicit_header = false;
    TEST_ASSERT_EQUAL_UINT32(51456U, airtime_us(&p, 20U));
}

static void test_ldro_flag_is_used_as_given(void)
{
    lora_params_t p = d13_with_sf(12U);
    TEST_ASSERT_EQUAL_UINT32(1810432U, airtime_us(&p, 35U));
    p.ldro = false;
    TEST_ASSERT_EQUAL_UINT32(1646592U, airtime_us(&p, 35U));
}

static void test_empty_and_largest_payload(void)
{
    lora_params_t p = lora_params_d13();
    TEST_ASSERT_EQUAL_UINT32(25856U, airtime_us(&p, 0U));
    TEST_ASSERT_EQUAL_UINT32(399616U, airtime_us(&p, 255U));
    p = d13_with_sf(12U);
    TEST_ASSERT_EQUAL_UINT32(9019392U, airtime_us(&p, 255U)); /* no overflow at the slowest setting */
}

static void test_payload_symbols_never_below_eight(void)
{
    /* SF12, implicit header, no CRC, empty payload: the ceil term is negative, so the payload has 8 symbols. */
    lora_params_t p = d13_with_sf(12U);
    p.explicit_header = false;
    p.crc_on = false;
    TEST_ASSERT_EQUAL_UINT32(663552U, airtime_us(&p, 0U));
}

static void test_ldro_needed(void)
{
    TEST_ASSERT_FALSE(airtime_ldro_needed(10U, 125000U));
    TEST_ASSERT_TRUE(airtime_ldro_needed(11U, 125000U)); /* 16.384 ms */
    TEST_ASSERT_TRUE(airtime_ldro_needed(12U, 125000U));
    TEST_ASSERT_FALSE(airtime_ldro_needed(11U, 250000U));
    TEST_ASSERT_TRUE(airtime_ldro_needed(12U, 250000U));
    TEST_ASSERT_FALSE(airtime_ldro_needed(12U, 500000U));
    TEST_ASSERT_FALSE(airtime_ldro_needed(7U, 125000U));
    /* invalid settings never need LDRO */
    TEST_ASSERT_FALSE(airtime_ldro_needed(13U, 125000U));
    TEST_ASSERT_FALSE(airtime_ldro_needed(6U, 125000U));
    TEST_ASSERT_FALSE(airtime_ldro_needed(12U, 62500U));
    TEST_ASSERT_FALSE(airtime_ldro_needed(12U, 0U));
}

static void test_invalid_parameters_give_zero(void)
{
    lora_params_t p = lora_params_d13();
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(NULL, 20U));
    p.sf = 6U;
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(&p, 20U));
    p.sf = 13U;
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(&p, 20U));
    p = lora_params_d13();
    p.bandwidth_hz = 62500U;
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(&p, 20U));
    p.bandwidth_hz = 0U;
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(&p, 20U));
    p = lora_params_d13();
    p.coding_rate = 0U;
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(&p, 20U));
    p.coding_rate = 5U;
    TEST_ASSERT_EQUAL_UINT32(0U, airtime_us(&p, 20U));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_d13_settings);
    RUN_TEST(test_frequency_sync_word_and_power_do_not_change_the_airtime);
    RUN_TEST(test_frame_without_tag_sf7);
    RUN_TEST(test_frame_with_tag_sf7);
    RUN_TEST(test_sf11_before_and_after_the_hop_count_byte);
    RUN_TEST(test_preliminary_model_values);
    RUN_TEST(test_other_bandwidths);
    RUN_TEST(test_coding_rate_preamble_crc_and_header);
    RUN_TEST(test_ldro_flag_is_used_as_given);
    RUN_TEST(test_empty_and_largest_payload);
    RUN_TEST(test_payload_symbols_never_below_eight);
    RUN_TEST(test_ldro_needed);
    RUN_TEST(test_invalid_parameters_give_zero);
    return UNITY_END();
}
