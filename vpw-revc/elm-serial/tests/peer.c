// SPDX-License-Identifier: GPL-3.0-or-later
// Binary stdin/stdout test peer. Never open a port or access hardware.
#include "../firmware/main/elm.h"
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

#ifdef WL_TEST_PEER
bool wl_sample(WlRead which, uint8_t frame[12], size_t *n) {
    static const uint8_t support[] = {0x48,0x6b,0x10,0x41,0x00,0x08,0x10,0x80,0x00,0xbb};
    static const uint8_t rpm[] = {0x48,0x6b,0x10,0x41,0x0c,0x1a,0xf8,0xb2};
    *n = which == WL_SUPPORT ? sizeof support : sizeof rpm;
    memcpy(frame, which == WL_SUPPORT ? support : rpm, *n);
    return true;
}
#endif

int main(void) {
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) < 0 || _setmode(_fileno(stdout), _O_BINARY) < 0) return 1;
#endif
    WlElm link;
    wl_init(&link);
    for (int b; (b = getchar()) != EOF;) {
        const char *reply = wl_feed(&link, (uint8_t)b);
        if (reply && (fputs(reply,stdout) == EOF || fflush(stdout))) return 1;
    }
    return ferror(stdin) ? 1 : 0;
}
