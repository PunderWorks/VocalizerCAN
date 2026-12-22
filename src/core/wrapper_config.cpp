// wrapper_config.cpp
#include "core/wrapper_config.h"

namespace vcan {

bool configValid(const WrapperConfig &c) {
  if (c.magic != kConfigMagic || c.layout != kConfigLayout) return false;
  if (c.nodeId < 1 || c.nodeId > 127) return false;
  for (size_t i = 0; i <= kLabelMax; i++) {
    char ch = c.label[i];
    if (ch == 0) return true;
    if (ch < 0x20 || ch > 0x7e) return false;
  }
  return false;  // no terminator
}

}  // namespace vcan
