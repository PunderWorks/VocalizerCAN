// can_timing.h
// The FlexCAN bit timing for the PunderWorks bus (PunderCAN docs/design.md,
// "Bit timing": 1 Mbit/s, sample point 80 %), and its CTRL1 fields.
//
// The CAN clock root is the 480 MHz USB PLL (PLL3) divided by 8: 60 MHz
// (CCM_CSCMR2 CAN_CLK_SEL 0, CAN_CLK_PODF 0). HCR never touches the CAN
// clock or any FlexCAN. A prescaler of 3 gives 20 MHz time quanta, so one bit
// is 20 tq: 1 sync + 8 propagation + 7 phase 1 + 4 phase 2, sampled after 16
// (80 %), with a resync jump of 3, the same 20-quantum split as the ESP32
// boards (1 + 15 + 4, SJW 3).
#pragma once

#include <stdint.h>

namespace vcan {

struct FlexcanTiming {
  uint16_t prescaler;  // CAN clock to time quanta (PRESDIV + 1), 1-256
  uint8_t propSeg;     // tq, 1-8
  uint8_t phaseSeg1;   // tq, 1-8
  uint8_t phaseSeg2;   // tq, 2-8
  uint8_t rjw;         // tq, 1-4

  uint32_t quanta() const { return 1u + propSeg + phaseSeg1 + phaseSeg2; }
  uint32_t bitrate(uint32_t clockHz) const { return clockHz / prescaler / quanta(); }
  // Sample point in tenths of a percent.
  uint32_t samplePermille() const { return 1000u * (1u + propSeg + phaseSeg1) / quanta(); }
  // Every field in range for FlexCAN's CTRL1.
  bool valid() const;
  // The CTRL1 bits for these fields (each written minus 1), nothing else set.
  uint32_t ctrl1() const;
};

constexpr uint32_t kCanClockHz = 60000000;
constexpr FlexcanTiming kBusTiming = {3, 8, 7, 4, 3};

}  // namespace vcan
