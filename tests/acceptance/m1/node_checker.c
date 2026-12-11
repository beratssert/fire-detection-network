/*
 * Calls the threshold and node loop functions of the firmware with the readings of T20 and T24 and compares the
 * result with the tables of the test plan. Exit code: 0 all passed, 1 at least one failed.
 * Frames are decoded here from their bytes (docs/frame-format.md), not with firmware code.
 */
#include <stdio.h>
#include <string.h>

#include "frame/frame.h"
#include "node/node.h"
#include "sensors/sensors.h"

#define BATTERY_MV 3300U
#define TYPE_HEARTBEAT 1
#define TYPE_ALARM 2

static int failed;

static void verdict(int ok)
{
    puts(ok ? "passed" : "FAILED");
    if (!ok) {
        failed++;
    }
}

static int frame_type(const uint8_t *f) { return f[8]; }
static int frame_flags(const uint8_t *f) { return f[9]; }

static unsigned long frame_counter(const uint8_t *f)
{
    return f[4] | ((unsigned long)f[5] << 8) | ((unsigned long)f[6] << 16) | ((unsigned long)f[7] << 24);
}

/* T20: every row is the first step of a new node, so the gas value is taken and the frame is a heartbeat at least. */
static void t20(void)
{
    static const struct {
        const char *name;
        int16_t temperature;
        uint16_t humidity;
        uint32_t gas;
        int flags;
        int alarm;
    } rows[] = {
        {"temperature 55.00", 5500, 5000, 100000, 0, 0},
        {"temperature 55.01", 5501, 5000, 100000, 1, 1},
        {"humidity 20.00", 2500, 2000, 100000, 0, 0},
        {"humidity 19.99", 2500, 1999, 100000, 2, 0},
        {"gas 20000", 2500, 5000, 20000, 0, 0},
        {"gas 19999", 2500, 5000, 19999, 4, 1},
        {"all three not available", INT16_MIN, 65535, 4294967295U, 0, 0},
    };

    puts("T20 - alarm thresholds at the limits");
    for (size_t i = 0; i < sizeof rows / sizeof rows[0]; i++) {
        sensor_reading_t reading = {rows[i].temperature, rows[i].humidity, rows[i].gas, BATTERY_MV};
        alarm_thresholds_t thresholds = alarm_thresholds_default();
        int flags = alarm_evaluate(&reading, &thresholds).alarm_flags;

        node_config_t config = node_config_default(1);
        node_t node;
        uint8_t frames[NODE_FRAMES_PER_STEP_MAX][FRAME_LEN_NO_TAG];
        if (!node_init(&node, &config)) {
            puts("  node_init failed: FAILED");
            failed++;
            return;
        }
        size_t n = node_step(&node, 0, &reading, frames, NODE_FRAMES_PER_STEP_MAX);
        int alarms = 0;
        int frames_ok = n > 0; /* the start-up heartbeat carries the flags too */
        for (size_t k = 0; k < n; k++) {
            alarms += frame_type(frames[k]) == TYPE_ALARM;
            frames_ok = frames_ok && frame_flags(frames[k]) == rows[i].flags;
        }
        printf("  %zu  expected: flags %d, alarm %-3s | got: flags %d, alarm %-3s, frame flags", i + 1,
               rows[i].flags, rows[i].alarm ? "yes" : "no", flags, alarms ? "yes" : "no");
        for (size_t k = 0; k < n; k++) {
            printf(" %d", frame_flags(frames[k]));
        }
        printf(" | %s: ", rows[i].name);
        verdict(flags == rows[i].flags && alarms == rows[i].alarm && frames_ok);
    }
}

/* T24: heartbeat every 180 s, gas every 300 s, one step per minute. "A4#6" = alarm, flags 4, counter 6. */
static void t24(void)
{
    static const char *const expected[13] = {
        [0] = "H0#0", [1] = "", [2] = "",  [3] = "H2#1", [4] = "", [5] = "", [6] = "H0#2", [7] = "", [8] = "",
        [9] = "H0#3", [10] = "A4#4", [11] = "A4#5", [12] = "A4#6 H4#7",
    };
    node_config_t config = node_config_default(1);
    node_t node;
    config.heartbeat_interval_s = 180;
    config.gas_interval_s = 300;

    puts("T24 - alarm and heartbeat due together (H = heartbeat, A = alarm; A4#6 = alarm, flags 4, counter 6)");
    if (!node_init(&node, &config)) {
        puts("  node_init failed: FAILED");
        failed++;
        return;
    }
    for (uint32_t minute = 0; minute < 13; minute++) {
        sensor_reading_t reading = {2500, 5000, 100000, BATTERY_MV};
        if (minute == 3) {
            reading.temperature_c_x100 = 3800;
            reading.humidity_rh_x100 = 1500;
        } else if (minute == 10) {
            reading.gas_resistance_ohm = 8000;
        }
        uint8_t frames[NODE_FRAMES_PER_STEP_MAX][FRAME_LEN_NO_TAG];
        size_t n = node_step(&node, minute * 60, &reading, frames, NODE_FRAMES_PER_STEP_MAX);
        char actual[80] = "";
        for (size_t k = 0; k < n; k++) {
            size_t used = strlen(actual);
            int type = frame_type(frames[k]);
            snprintf(actual + used, sizeof actual - used, "%s%c%d#%lu", k ? " " : "",
                     type == TYPE_HEARTBEAT ? 'H' : type == TYPE_ALARM ? 'A' : '?', frame_flags(frames[k]),
                     frame_counter(frames[k]));
        }
        printf("  minute %2u  expected: %-9s | got: %-9s | ", (unsigned)minute,
               *expected[minute] ? expected[minute] : "-", *actual ? actual : "-");
        verdict(strcmp(actual, expected[minute]) == 0);
    }
}

int main(void)
{
    t20();
    putchar('\n');
    t24();
    printf("\nRESULT: %s (%d rows failed)\n", failed ? "FAILED" : "passed", failed);
    return failed ? 1 : 0;
}
