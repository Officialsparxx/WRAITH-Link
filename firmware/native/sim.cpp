// SPDX-License-Identifier: GPL-3.0-or-later
#include "simulator.hpp"

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

// One interactive, binary-transparent peer per process. Never open a COM port.
int main() {
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1 ||
        _setmode(_fileno(stdout), _O_BINARY) == -1) {
        return 1;
    }
#endif
    wraith_link::Simulator simulator;
    for (int byte; (byte = getchar()) != EOF;) {
        const char* reply = simulator.feed(static_cast<unsigned char>(byte));
        if (reply && (fputs(reply, stdout) == EOF || fflush(stdout) != 0)) {
            return 1;
        }
    }
    return ferror(stdin) ? 1 : 0;
}
