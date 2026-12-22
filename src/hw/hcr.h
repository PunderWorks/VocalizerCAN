// hcr.h
// HCR's own functions, called by address. The addresses come from the HCR
// profile (scripts/firmware/profiles/<name>.json) as build defines
// (scripts/firmware/hcr_profile.py). They are in ITCM, beyond a BL's reach
// from flash, so they are called through pointers (BLX register, bit 0 set:
// Thumb).
#pragma once

#include <stdint.h>

#if !defined(HCR_SETUP) || !defined(HCR_LOOP) || !defined(HCR_YIELD) || !defined(HCR_TOKEN) || !defined(HCR_MILLIS_COUNT)
#error "HCR profile defines missing: build through platformio.ini (scripts/firmware/hcr_profile.py)"
#endif

namespace hcr {

inline void setup() { ((void (*)(void))(HCR_SETUP | 1u))(); }
inline void loop() { ((void (*)(void))(HCR_LOOP | 1u))(); }
inline void yield() { ((void (*)(void))(HCR_YIELD | 1u))(); }
// Runs one command token, as HCR's serial ports do after framing a line.
inline void token(char *t) { ((void (*)(char *))(HCR_TOKEN | 1u))(t); }
// Teensyduino's systick_millis_count: milliseconds since start-up.
inline uint32_t millis() { return *(volatile uint32_t *)HCR_MILLIS_COUNT; }

// The std::string HCR's reply sender takes (libstdc++, 32-bit): pointer,
// length, then the short-string buffer.
struct String {
  const char *data;
  uint32_t length;
};

}  // namespace hcr
