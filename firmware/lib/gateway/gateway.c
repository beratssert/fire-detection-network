#include "gateway/gateway.h"

#include <stdbool.h>

/*
 * Appends text to a fixed buffer. After the first write that does not fit, ok stays false and nothing more is written;
 * the caller checks ok once at the end. One byte is always kept free for the terminating '\0'.
 */
typedef struct {
    char *buf;
    size_t size;
    size_t len;
    bool ok;
} line_writer_t;

static line_writer_t writer_init(char *buf, size_t buf_size)
{
    line_writer_t w = {buf, buf_size, 0U, (buf != NULL) && (buf_size > 0U)};
    return w;
}

static void put_char(line_writer_t *w, char c)
{
    if (!w->ok || (w->len + 1U >= w->size)) {
        w->ok = false;
        return;
    }
    w->buf[w->len] = c;
    w->len++;
}

static void put_str(line_writer_t *w, const char *s)
{
    while (*s != '\0') {
        put_char(w, *s);
        s++;
    }
}

static void put_uint(line_writer_t *w, uint32_t value)
{
    char digits[10]; /* UINT32_MAX has 10 decimal digits */
    size_t n = 0U;
    do {
        digits[n] = (char)('0' + (value % 10U));
        n++;
        value /= 10U;
    } while (value != 0U);
    while (n > 0U) {
        n--;
        put_char(w, digits[n]);
    }
}

/* Writes value / divisor with `decimals` decimals, without floating point; divisor is 2 (decimals 1) or 4 (2). */
static void put_fixed(line_writer_t *w, int32_t value, uint32_t divisor, uint32_t decimals)
{
    uint32_t magnitude = (value < 0) ? (uint32_t)(-value) : (uint32_t)value;
    uint32_t scale = (decimals == 1U) ? 10U : 100U;
    uint32_t fraction = (magnitude % divisor) * (scale / divisor);

    if (value < 0) {
        put_char(w, '-');
    }
    put_uint(w, magnitude / divisor);
    put_char(w, '.');
    if ((decimals == 2U) && (fraction < 10U)) {
        put_char(w, '0');
    }
    put_uint(w, fraction);
}

static void put_rssi(line_writer_t *w, int16_t rssi_half_db)
{
    put_fixed(w, rssi_half_db, 2U, 1U);
}

static void put_snr(line_writer_t *w, int8_t snr_quarter_db)
{
    put_fixed(w, snr_quarter_db, 4U, 2U);
}

static void put_hex(line_writer_t *w, const uint8_t *bytes, size_t len)
{
    static const char hex_digits[] = "0123456789abcdef";
    for (size_t i = 0U; i < len; i++) {
        put_char(w, hex_digits[bytes[i] >> 4]);
        put_char(w, hex_digits[bytes[i] & 0x0FU]);
    }
}

static const char *auth_text(gateway_auth_t auth)
{
    switch (auth) {
    case GATEWAY_AUTH_NONE:
        return "none";
    case GATEWAY_AUTH_OK:
        return "ok";
    case GATEWAY_AUTH_BAD_TAG:
        return "bad_tag";
    case GATEWAY_AUTH_REPLAY:
        return "replay";
    default:
        return NULL;
    }
}

static bool is_version_char(char c)
{
    return ((c >= '0') && (c <= '9')) || ((c >= 'a') && (c <= 'z')) || ((c >= 'A') && (c <= 'Z')) || (c == '.') ||
           (c == '_') || (c == '-');
}

static bool is_valid_version(const char *fw_version)
{
    size_t len = 0U;
    if (fw_version == NULL) {
        return false;
    }
    while (fw_version[len] != '\0') {
        if (!is_version_char(fw_version[len]) || (len >= GATEWAY_FW_VERSION_MAX)) {
            return false;
        }
        len++;
    }
    return len > 0U;
}

/* Ends the line with '\n' and '\0' and returns its length, or 0 if it did not fit. */
static size_t finish(line_writer_t *w)
{
    put_char(w, '\n');
    if (!w->ok) {
        if ((w->buf != NULL) && (w->size > 0U)) {
            w->buf[0] = '\0';
        }
        return 0U;
    }
    w->buf[w->len] = '\0';
    return w->len;
}

size_t gateway_line_frame(char *buf, size_t buf_size, int16_t rssi_half_db, int8_t snr_quarter_db,
                          gateway_auth_t auth, const uint8_t *frame, size_t frame_len)
{
    line_writer_t w = writer_init(buf, buf_size);
    const char *auth_str = auth_text(auth);

    if ((auth_str == NULL) || (frame_len > GATEWAY_FRAME_MAX) || ((frame == NULL) && (frame_len > 0U))) {
        w.ok = false;
        return finish(&w);
    }
    put_str(&w, "F,");
    put_rssi(&w, rssi_half_db);
    put_char(&w, ',');
    put_snr(&w, snr_quarter_db);
    put_char(&w, ',');
    put_str(&w, auth_str);
    put_char(&w, ',');
    if (frame_len > 0U) {
        put_hex(&w, frame, frame_len);
    }
    return finish(&w);
}

size_t gateway_line_start(char *buf, size_t buf_size, const char *fw_version)
{
    line_writer_t w = writer_init(buf, buf_size);

    if (!is_valid_version(fw_version)) {
        w.ok = false;
        return finish(&w);
    }
    put_str(&w, "# start role=gateway fw=");
    put_str(&w, fw_version);
    return finish(&w);
}

size_t gateway_line_crc_error(char *buf, size_t buf_size, int16_t rssi_half_db, int8_t snr_quarter_db)
{
    line_writer_t w = writer_init(buf, buf_size);

    put_str(&w, "# crc_error rssi=");
    put_rssi(&w, rssi_half_db);
    put_str(&w, " snr=");
    put_snr(&w, snr_quarter_db);
    return finish(&w);
}

size_t gateway_line_radio_error(char *buf, size_t buf_size)
{
    line_writer_t w = writer_init(buf, buf_size);

    put_str(&w, "# radio_error");
    return finish(&w);
}

size_t gateway_line_overflow(char *buf, size_t buf_size, uint32_t dropped)
{
    line_writer_t w = writer_init(buf, buf_size);

    put_str(&w, "# overflow dropped=");
    put_uint(&w, dropped);
    return finish(&w);
}
