// can_timing.cpp
#include "core/can_timing.h"

namespace vcan {

// CTRL1 (i.MX RT1060 reference manual, FlexCAN; the bit positions as in
// PJRC's FlexCAN_T4 imxrt_flexcan.h): PRESDIV 31-24, RJW 23-22, PSEG1 21-19,
// PSEG2 18-16, PROPSEG 2-0.
bool FlexcanTiming::valid() const {
  return prescaler >= 1 && prescaler <= 256 && propSeg >= 1 && propSeg <= 8 && phaseSeg1 >= 1 &&
         phaseSeg1 <= 8 && phaseSeg2 >= 2 && phaseSeg2 <= 8 && rjw >= 1 && rjw <= 4 && rjw <= phaseSeg2;
}

uint32_t FlexcanTiming::ctrl1() const {
  return ((uint32_t)(prescaler - 1) << 24) | ((uint32_t)(rjw - 1) << 22) | ((uint32_t)(phaseSeg1 - 1) << 19) |
         ((uint32_t)(phaseSeg2 - 1) << 16) | (uint32_t)(propSeg - 1);
}

}  // namespace vcan
