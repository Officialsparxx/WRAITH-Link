// Pass limits for the joint checks, in millivolts. test_limits.py reads them from here and compares them with the simulated circuit.
#pragma once
#define FOLLOW_MAX 250   // how far pin 10 moves when pin 9 is let go. 0 when the two joints are apart, 500 or more when they touch
#define REST_MAX 150     // pin 10 at rest. It should be 0
#define REST_USABLE 800  // up to here the chip still reads it as low, so the tests can go on
#define PATH_MIN 60      // how far pin 10 rises, pump off, when pin 9 goes low. About 260 to 400 when R7, Q2, D5, R9 and R10 all connect
#define R13_MIN 2000     // pin 9 against the chip's own pull-down. Only R13 can hold it up
#define GROUND_MIN 150   // pin 10 against the chip's own pull-up. Lower than this is a short to ground
#define GROUND_MAX 1500  // higher than this means R14 or R11 does not reach ground
