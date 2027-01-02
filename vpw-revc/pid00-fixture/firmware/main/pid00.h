// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated Rev C experiment. No serial or GPIO operations. Only Mode 01 PID 00.
// The full exchange is timed relative to one SOF. No automatic retries.
#pragma once
#include <stdint.h>
#include <stdbool.h>

enum {
    PHASES = 49, RELEASE_US = 4744, RX_END_US = RELEASE_US + 120000,
    // J1850 Table 5 receive windows. EOF >239 us, IFS >280 us.
    // 300 us is nominal transmit separation, not the RX lower bound.
    MIN_GAP_US = 281, EOF_US = 240, MAX_EDGE_DELAY_US = 22, QUALIFY_US = 3,
    RUNNING = 0, ECHO_COMPLETE = 1, REPLY_OK = 2,
    BUSY = -1, NO_ECHO = -2, CONFLICT = -3, BAD_WIDTH = -4,
    LATE = -5, TIMER_ERROR = -6, ECHO_ONLY = -7, OTHER = -8,
    CRC_BAD = -9, INCOMPLETE = -10, INTEGRITY = -11, STUCK = -12
};

static const uint8_t query[6] = {0x68, 0x6A, 0xF1, 0x01, 0x00, 0x17};

static uint8_t j1850_crc(const uint8_t *data, int count) {
    uint8_t r = 255;
    for (int i = 0; i < count; ++i) {
        r ^= data[i];
        for (int j = 0; j < 8; ++j) r = (uint8_t)((r << 1) ^ (r & 128 ? 0x1d : 0));
    }
    return (uint8_t)(r ^ 255);
}

static int phase_width(int phase) {
    if (!phase) return 200;
    int bit = phase - 1;
    bool one = (query[bit / 8] & (0x80 >> (bit % 8))) != 0;
    return one == ((phase & 1) == 0) ? 64 : 128;
}

typedef struct {
    int phase, at, next, last, raw_at, changed, seen;
    bool raw, stable;
} Tx;

static int tx_init(Tx *s, bool busy) {
    *s = (Tx){.next = 200};
    if (busy) return BUSY;
    int total = 0;
    for (int i = 0; i < PHASES; ++i) total += phase_width(i);
    if (total != RELEASE_US || j1850_crc(query, 5) != query[5]) return INTEGRITY;
    return RUNNING;
}

static bool acceptable(int phase, int us) {
    int w = phase_width(phase);
    if (w == 200) return us >= 182 && us <= 218;
    if (w == 64) return us >= 49 && us <= 79;
    return us >= 112 && us <= 145;
}

// Each new active phase is a single pulse authorized separately by the caller.
// A passive phase cannot initiate an output. An unexpected level, bad echo,
// or missed sampling deadline ends the experiment before any next pulse.
static int tx_step(Tx *s, int us, bool level) {
    if (us < s->last || us - s->last > 8) return LATE;
    s->last = us;
    if (level != s->raw) {
        s->raw = level;
        s->raw_at = us;
    }
    bool active = !(s->phase & 1);
    if (s->raw != s->stable && us - s->raw_at >= QUALIFY_US) {
        int lag = s->raw_at - s->at;
        if (s->seen != s->phase || level != active || lag < 0 || lag > MAX_EDGE_DELAY_US)
            return CONFLICT;
        if (s->phase && !acceptable(s->phase - 1, s->raw_at - s->changed)) return BAD_WIDTH;
        s->stable = level;
        s->changed = s->raw_at;
        ++s->seen;
    }
    if (us - s->at >= MAX_EDGE_DELAY_US + QUALIFY_US && s->seen == s->phase)
        return s->phase ? CONFLICT : NO_ECHO;
    if (s->phase == PHASES) {
        if (s->seen == PHASES + 1 && !s->raw && !s->stable) return ECHO_COMPLETE;
        return RUNNING;
    }
    if (us >= s->next) {
        if (us - s->next > 4) return LATE;
        if (s->seen != s->phase + 1 || s->stable != active) return CONFLICT;
        // A high bus at the end of a passive phase vetoes the next pulse,
        // including a just-arrived high still inside the debounce interval.
        if (!active && level) return CONFLICT;
        s->at = s->next;
        if (++s->phase != PHASES) s->next += phase_width(s->phase);
    }
    return RUNNING;
}

typedef struct {
    int last, changed, edges, started, bits, discarded, crc_errors;
    bool high, frame;
    uint8_t data[10];
} Rx;

static int rx_finish(Rx *s) {
    s->frame = false;
    if (s->bits == 80) {
        if (s->data[9] != j1850_crc(s->data, 9)) ++s->crc_errors;
        else if (s->data[0] == 0x48 && s->data[1] == 0x6b && s->data[2] == 0x10 &&
                 s->data[3] == 0x41 && s->data[4] == 0x00) return REPLY_OK;
    }
    ++s->discarded;
    return RUNNING;
}

// Keep listening through unrelated frames. No search inside a partial frame.
// The capture window is absolute even on a busy or malformed input.
static int rx_step(Rx *s, int us, bool high) {
    if (us < s->last || us - s->last > 24) return LATE;
    s->last = us;
    if (us >= RX_END_US) {
        if (s->frame) return INCOMPLETE;
        if (s->crc_errors) return CRC_BAD;
        return s->edges ? OTHER : ECHO_ONLY;
    }
    int held = us - s->changed;
    if (!s->high && held >= EOF_US && s->frame && s->bits >= 0) {
        if (rx_finish(s) == REPLY_OK) return REPLY_OK;
    }
    if (high == s->high) return high && held > 300 ? STUCK : RUNNING;
    s->changed = us;
    ++s->edges;
    s->high = high;
    if (high && held >= MIN_GAP_US) {
        s->frame = true;
        s->started = us;
        s->bits = -1;
        for (int i = 0; i < 10; ++i) s->data[i] = 0;
    } else if (s->frame) {
        if (s->bits < 0 && !high && held >= 164 && held <= 239) s->bits = 0;
        else if (s->bits >= 0 && s->bits < 80 && held >= 35 && held <= 163) {
            int i = s->bits++ / 8;
            s->data[i] = (uint8_t)((s->data[i] << 1) | ((held <= 96) == !high));
        } else {
            ++s->discarded;
            s->frame = false;
        }
    }
    return RUNNING;
}
