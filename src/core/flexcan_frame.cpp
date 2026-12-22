// flexcan_frame.cpp
#include "core/flexcan_frame.h"

#include <string.h>

namespace vcan {

namespace {
constexpr uint32_t kSrr = 1u << 22;
constexpr uint32_t kIde = 1u << 21;
constexpr uint32_t kRtr = 1u << 20;
}  // namespace

bool toMailbox(const CanardCANFrame &f, uint8_t code, MbWords *out) {
  if (!(f.id & CANARD_CAN_FRAME_EFF) || (f.id & (CANARD_CAN_FRAME_RTR | CANARD_CAN_FRAME_ERR)) || f.data_len > 8)
    return false;
  uint8_t d[8] = {0};
  memcpy(d, f.data, f.data_len);
  out->id = f.id & CANARD_CAN_EXT_ID_MASK;
  out->data[0] = ((uint32_t)d[0] << 24) | ((uint32_t)d[1] << 16) | ((uint32_t)d[2] << 8) | d[3];
  out->data[1] = ((uint32_t)d[4] << 24) | ((uint32_t)d[5] << 16) | ((uint32_t)d[6] << 8) | d[7];
  // SRR is recessive (1) in an extended frame.
  out->cs = ((uint32_t)(code & 0xF) << 24) | kSrr | kIde | ((uint32_t)f.data_len << 16);
  return true;
}

bool fromMailbox(const MbWords &mb, CanardCANFrame *out) {
  if (!(mb.cs & kIde) || (mb.cs & kRtr)) return false;
  memset(out, 0, sizeof(*out));
  out->id = (mb.id & CANARD_CAN_EXT_ID_MASK) | CANARD_CAN_FRAME_EFF;
  uint8_t len = (uint8_t)((mb.cs >> 16) & 0xF);
  out->data_len = len > 8 ? 8 : len;
  for (int i = 0; i < 4; i++) {
    out->data[i] = (uint8_t)(mb.data[0] >> (24 - 8 * i));
    out->data[4 + i] = (uint8_t)(mb.data[1] >> (24 - 8 * i));
  }
  // Bytes past the DLC are whatever the buffer held: clear them.
  for (int i = out->data_len; i < 8; i++) out->data[i] = 0;
  return true;
}

}  // namespace vcan
