// wrapper_config.h
// What a builder sets for their vocalizer: its CAN node ID and its label.
// HCR's Config.txt can't hold them (v7 removes keys it doesn't know), so
// they are written into the patched image by scripts/firmware/patch_hcr.py,
// at the address the BlobHeader gives. The layout is shared with that script:
// change both together, and bump kConfigLayout.
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace vcan {

constexpr uint32_t kConfigMagic = 0x47464356;  // "VCFG"
constexpr uint8_t kConfigLayout = 1;
constexpr size_t kLabelMax = 32;               // punder_can::serial::kMaxLabel

struct WrapperConfig {
  uint32_t magic;
  uint8_t layout;
  uint8_t nodeId;            // 1-127
  uint8_t reserved[2];
  char label[kLabelMax + 1]; // NUL-terminated printable ASCII; "" for none
  uint8_t pad[3];
};
static_assert(sizeof(WrapperConfig) == 44, "patch_hcr.py writes 44 bytes");
static_assert(offsetof(WrapperConfig, nodeId) == 5, "patch_hcr.py layout");
static_assert(offsetof(WrapperConfig, label) == 8, "patch_hcr.py layout");

// True if `c` can be used as it is. The firmware falls back to its defaults
// (and reports a warning) when it can't.
bool configValid(const WrapperConfig &c);

}  // namespace vcan
