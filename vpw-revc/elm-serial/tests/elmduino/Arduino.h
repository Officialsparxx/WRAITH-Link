// SPDX-License-Identifier: GPL-3.0-or-later
// Desktop test double for an Arduino Stream. No serial ports or timers.
#pragma once
#include <ctype.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

using byte = uint8_t;
#define F(x) (x)
struct DebugSink {
    template<class... T> void print(T...) {}
    template<class... T> void println(T...) {}
};
static DebugSink Serial;
inline uint32_t& clock_ms() { static uint32_t t; return t; }
inline uint32_t millis() { return ++clock_ms(); }
inline void delay(unsigned n) { clock_ms() += n; }

extern "C" const char *adapter_feed(uint8_t ch);
class Stream {
    char reply[192] = {};
    unsigned in = 0, out = 0;
public:
    char commands[768] = {};
    unsigned count = 0;
    int available() const { return static_cast<int>(in-out); }
    int read() { return in==out ? -1 : reply[out++]; }
    void print(const char *p) { while (*p) print(*p++); }
    void print(char ch) {
        if (count + 1 >= sizeof commands) abort();
        commands[count++] = ch == '\r' ? '|' : ch;
        const char *s = adapter_feed(static_cast<uint8_t>(ch));
        if (s) {
            if (in != out || strlen(s) >= sizeof reply) abort();
            strcpy(reply, s);
            out = 0;
            in = static_cast<unsigned>(strlen(s));
        }
    }
};
