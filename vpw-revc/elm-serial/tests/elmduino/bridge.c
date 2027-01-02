// SPDX-License-Identifier: GPL-3.0-or-later
// Build with WRAITH-Link/vpw-revc/elm-serial/tests on the include path.
// Reuse the exact native-only sample implementation and the real command parser.
#define main unused_peer_entry_point
#include "peer.c"
#undef main

static WlElm link;
void adapter_reset(void) { wl_init(&link); }
const char *adapter_id(void) { return WL_ID; }
const char *adapter_feed(uint8_t ch) { return wl_feed(&link, ch); }
