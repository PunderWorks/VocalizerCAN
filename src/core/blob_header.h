// blob_header.h
// The first bytes of the wrapper's image: what scripts/firmware/patch_hcr.py
// needs to splice it into HCR's firmware, so the script reads a plain binary
// and never an ELF. The layout is shared with that script: change both
// together, and bump kBlobLayout.
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace vcan {

constexpr uint32_t kBlobMagic = 0x4E414356;  // "VCAN"
constexpr uint32_t kBlobLayout = 1;
constexpr size_t kProfileNameMax = 16;

struct BlobHeader {
  uint32_t magic;
  uint32_t layout;
  uint32_t blobStart;   // flash address of this header: the blob's base
  uint32_t blobEnd;     // flash address just past the blob
  uint32_t ramStart;    // the OCRAM the wrapper owns: HCR's heap must stop here
  uint32_t ramEnd;
  uint32_t mainEntry;   // replaces HCR's main() (Thumb address, bit 0 set)
  uint32_t replyEntry;  // HCR's reply sender jumps here (Thumb address)
  uint32_t config;      // the WrapperConfig
  uint32_t version;     // major << 16 | minor << 8 | patch
  char profile[kProfileNameMax];  // the HCR build it was linked against, e.g. "hcr7"
};
static_assert(sizeof(BlobHeader) == 56, "patch_hcr.py reads 56 bytes");
static_assert(offsetof(BlobHeader, profile) == 40, "patch_hcr.py layout");

}  // namespace vcan
