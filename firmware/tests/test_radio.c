/* Host tests of the radio command bytes (firmware/lib/radio). Expected bytes from ST's STM32CubeWL driver. */
#include <string.h>

#include "airtime/airtime.h"
#include "radio/radio.h"
#include "unity.h"

void setUp(void) {}
void tearDown(void) {}

static radio_cmd_t cmds[RADIO_CONFIG_COMMANDS + 1U];

static void assert_cmd(size_t index, uint8_t opcode, const uint8_t *params, uint8_t len)
{
    TEST_ASSERT_EQUAL_HEX8_MESSAGE(opcode, cmds[index].opcode, "opcode");
    TEST_ASSERT_EQUAL_UINT8_MESSAGE(len, cmds[index].len, "length");
    TEST_ASSERT_EQUAL_HEX8_ARRAY(params, cmds[index].params, len);
}

static size_t config(const lora_params_t *p, uint8_t payload_len)
{
    memset(cmds, 0xAA, sizeof cmds);
    return radio_config_commands(p, payload_len, cmds, RADIO_CONFIG_COMMANDS);
}

/* --- the complete D13 sequence --- */

static void test_d13_command_sequence(void)
{
    lora_params_t p = lora_params_d13();
    TEST_ASSERT_EQUAL_size_t(11U, RADIO_CONFIG_COMMANDS);
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));

    const uint8_t calibrate[] = {0xD7, 0xDB};             /* 863-870 MHz band */
    const uint8_t lora[] = {0x01};
    const uint8_t frequency[] = {0x36, 0x41, 0x99, 0x99}; /* 868.1 MHz */
    const uint8_t pa[] = {0x04, 0x07, 0x00, 0x01};        /* RFO_HP, ST's setting */
    const uint8_t ocp[] = {0x08, 0xE7, 0x38};             /* register 0x08E7: 160 mA */
    const uint8_t tx[] = {0x0E, 0x02};                    /* +14 dBm, 40 us ramp */
    const uint8_t base[] = {0x00, 0x00};
    const uint8_t modulation[] = {0x07, 0x04, 0x01, 0x00}; /* SF7, 125 kHz, 4/5, LDRO off */
    const uint8_t packet[] = {0x00, 0x08, 0x00, 0x14, 0x01, 0x00}; /* preamble 8, explicit, 20 B, CRC on, IQ normal */
    const uint8_t sync[] = {0x07, 0x40, 0x14, 0x24};      /* register 0x0740: private sync word 0x12 */
    const uint8_t irq[] = {0x02, 0x63, 0x02, 0x63, 0x00, 0x00, 0x00, 0x00};

    assert_cmd(0, 0x98, calibrate, sizeof calibrate);
    assert_cmd(1, 0x8A, lora, sizeof lora);
    assert_cmd(2, 0x86, frequency, sizeof frequency);
    assert_cmd(3, 0x95, pa, sizeof pa);
    assert_cmd(4, 0x0D, ocp, sizeof ocp);
    assert_cmd(5, 0x8E, tx, sizeof tx);
    assert_cmd(6, 0x8F, base, sizeof base);
    assert_cmd(7, 0x8B, modulation, sizeof modulation);
    assert_cmd(8, 0x8C, packet, sizeof packet);
    assert_cmd(9, 0x0D, sync, sizeof sync);
    assert_cmd(10, 0x08, irq, sizeof irq);
}

static void test_nothing_is_written_after_the_sequence(void)
{
    lora_params_t p = lora_params_d13();
    memset(cmds, 0xAA, sizeof cmds);
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, radio_config_commands(&p, 20U, cmds, RADIO_CONFIG_COMMANDS + 1U));
    TEST_ASSERT_EQUAL_HEX8(0xAA, cmds[RADIO_CONFIG_COMMANDS].opcode);
}

/* --- single settings --- */

static void test_frequency_words(void)
{
    uint8_t out[4];
    radio_frequency_word(868100000U, out);
    const uint8_t eu868[] = {0x36, 0x41, 0x99, 0x99};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(eu868, out, 4);
    radio_frequency_word(915000000U, out);
    const uint8_t us915[] = {0x39, 0x30, 0x00, 0x00};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(us915, out, 4);
    radio_frequency_word(433920000U, out);
    const uint8_t eu433[] = {0x1B, 0x1E, 0xB8, 0x51};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(eu433, out, 4);
    radio_frequency_word(960000000U, out); /* no overflow at the top of the range */
    const uint8_t top[] = {0x3C, 0x00, 0x00, 0x00};
    TEST_ASSERT_EQUAL_HEX8_ARRAY(top, out, 4);
}

static void test_sync_word_registers(void)
{
    uint8_t out[2];
    radio_sync_word_registers(0x12, out); /* private */
    TEST_ASSERT_EQUAL_HEX8(0x14, out[0]);
    TEST_ASSERT_EQUAL_HEX8(0x24, out[1]);
    radio_sync_word_registers(0x34, out); /* public LoRaWAN */
    TEST_ASSERT_EQUAL_HEX8(0x34, out[0]);
    TEST_ASSERT_EQUAL_HEX8(0x44, out[1]);
}

static void test_image_calibration_bands(void)
{
    static const struct {
        uint32_t hz;
        uint8_t band[2];
    } cases[] = {
        {915000000U, {0xE1, 0xE9}}, {868100000U, {0xD7, 0xDB}}, {800000000U, {0xC1, 0xC5}},
        {490000000U, {0x75, 0x81}}, {433920000U, {0x6B, 0x6F}},
    };
    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        lora_params_t p = lora_params_d13();
        p.frequency_hz = cases[i].hz;
        TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));
        assert_cmd(0, 0x98, cases[i].band, 2);
    }
}

static void test_other_modulation_and_packet_settings(void)
{
    lora_params_t p = lora_params_d13();
    p.sf = 12U;
    p.bandwidth_hz = 250000U;
    p.coding_rate = 4U;
    p.ldro = true;
    p.preamble_symbols = 0x0110U;
    p.explicit_header = false;
    p.crc_on = false;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 255U));
    const uint8_t modulation[] = {0x0C, 0x05, 0x04, 0x01};
    const uint8_t packet[] = {0x01, 0x10, 0x01, 0xFF, 0x00, 0x00};
    assert_cmd(7, 0x8B, modulation, sizeof modulation);
    assert_cmd(8, 0x8C, packet, sizeof packet);
    p.bandwidth_hz = 500000U;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 255U));
    TEST_ASSERT_EQUAL_HEX8(0x06, cmds[7].params[1]);
}

static void test_tx_power_limits_and_sign(void)
{
    lora_params_t p = lora_params_d13();
    p.tx_power_dbm = 22;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));
    TEST_ASSERT_EQUAL_HEX8(0x16, cmds[5].params[0]);
    p.tx_power_dbm = -9;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));
    TEST_ASSERT_EQUAL_HEX8(0xF7, cmds[5].params[0]);
    TEST_ASSERT_EQUAL_HEX8(0x02, cmds[5].params[1]);
}

/* --- packet status in the units of lib/gateway --- */

static void test_packet_status_conversion(void)
{
    /* Get_PacketStatus: RSSI = -RssiPkt / 2 dBm, SNR = SnrPkt / 4 dB (signed). gateway_line_frame takes half and
     * quarter dB steps, e.g. "F,-87.5,6.25,..." for RssiPkt 175 and SnrPkt 25. */
    TEST_ASSERT_EQUAL_INT16(-175, radio_rssi_half_db(175U));
    TEST_ASSERT_EQUAL_INT16(0, radio_rssi_half_db(0U));
    TEST_ASSERT_EQUAL_INT16(-255, radio_rssi_half_db(255U));
    TEST_ASSERT_EQUAL_INT8(25, radio_snr_quarter_db(25U));
    TEST_ASSERT_EQUAL_INT8(-10, radio_snr_quarter_db(0xF6U));
    TEST_ASSERT_EQUAL_INT8(-128, radio_snr_quarter_db(0x80U));
}

/* --- invalid input: 0 and nothing written --- */

static void assert_rejected(const lora_params_t *p, uint8_t payload_len, size_t max_cmds)
{
    memset(cmds, 0xAA, sizeof cmds);
    TEST_ASSERT_EQUAL_size_t(0U, radio_config_commands(p, payload_len, cmds, max_cmds));
    TEST_ASSERT_EQUAL_HEX8(0xAA, cmds[0].opcode);
}

static void test_invalid_settings_are_rejected(void)
{
    lora_params_t p = lora_params_d13();
    assert_rejected(NULL, 20U, RADIO_CONFIG_COMMANDS);
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS - 1U);
    TEST_ASSERT_EQUAL_size_t(0U, radio_config_commands(&p, 20U, NULL, RADIO_CONFIG_COMMANDS));

    p.sf = 6U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p = lora_params_d13();
    p.bandwidth_hz = 62500U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p = lora_params_d13();
    p.coding_rate = 5U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p = lora_params_d13();
    p.frequency_hz = 149999999U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p.frequency_hz = 960000001U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p.frequency_hz = 400000000U; /* in range, but no image calibration band below 425 MHz */
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p = lora_params_d13();
    p.tx_power_dbm = 23;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p.tx_power_dbm = -10;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
}

/* --- boundaries (suggestion S26) --- */

static void test_boundaries_of_the_checks(void)
{
    lora_params_t p = lora_params_d13();
    p.sf = 13U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p = lora_params_d13();
    p.coding_rate = 0U;
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p = lora_params_d13();
    p.frequency_hz = 425000000U; /* the band starts above 425 MHz */
    assert_rejected(&p, 20U, RADIO_CONFIG_COMMANDS);
    p.frequency_hz = 425000001U;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));
    p.frequency_hz = 960000000U;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));
}

static void test_another_sync_word_in_the_sequence(void)
{
    lora_params_t p = lora_params_d13();
    p.sync_word = 0x34;
    TEST_ASSERT_EQUAL_size_t(RADIO_CONFIG_COMMANDS, config(&p, 20U));
    const uint8_t sync[] = {0x07, 0x40, 0x34, 0x44};
    assert_cmd(9, 0x0D, sync, sizeof sync);
}

static void test_missing_output_is_ignored(void)
{
    radio_frequency_word(868100000U, NULL);
    radio_sync_word_registers(0x12, NULL);
    TEST_PASS();
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_d13_command_sequence);
    RUN_TEST(test_nothing_is_written_after_the_sequence);
    RUN_TEST(test_frequency_words);
    RUN_TEST(test_sync_word_registers);
    RUN_TEST(test_image_calibration_bands);
    RUN_TEST(test_other_modulation_and_packet_settings);
    RUN_TEST(test_tx_power_limits_and_sign);
    RUN_TEST(test_packet_status_conversion);
    RUN_TEST(test_invalid_settings_are_rejected);
    RUN_TEST(test_boundaries_of_the_checks);
    RUN_TEST(test_another_sync_word_in_the_sequence);
    RUN_TEST(test_missing_output_is_ignored);
    return UNITY_END();
}
