/* header.c
 * The blob header (core/blob_header.h) and the default settings
 * (core/wrapper_config.h). In C so the addresses are plain static data with
 * relocations, never run-time initialization: the patcher reads them from
 * the binary.
 */
#include <stdint.h>

#include "version.h"

#ifndef HCR_PROFILE
#error "HCR_PROFILE missing: build through platformio.ini (scripts/firmware/hcr_profile.py)"
#endif

/* Mirrors of the C++ structs; core/blob_header.h and core/wrapper_config.h
 * hold the static_asserts on their layout, test_core checks these match. */
struct vcan_blob_header {
  uint32_t magic, layout, blobStart, blobEnd, ramStart, ramEnd, mainEntry, replyEntry, config, version;
  char profile[16];
};

struct vcan_wrapper_config {
  uint32_t magic;
  uint8_t layout;
  uint8_t nodeId;
  uint8_t reserved[2];
  char label[33];
  uint8_t pad[3];
};

extern char __blob_end[], __ram_start[], __ram_end[];
void vcan_main(void);
void vcan_reply_hook(void);

/* Node VCAN_DEFAULT_NODE_ID (punder_can::node_ids::kVocalizer) and label "vocalizer" until
 * patch_hcr.py writes the builder's own. */
__attribute__((used, section(".rodata.vcan_config"))) const struct vcan_wrapper_config vcan_config = {
    0x47464356u, 1, VCAN_DEFAULT_NODE_ID, {0, 0}, "vocalizer", {0, 0, 0}};

__attribute__((used, section(".vcan_header"))) const struct vcan_blob_header vcan_header = {
    0x4E414356u,
    1,
    (uint32_t)&vcan_header,
    (uint32_t)__blob_end,
    (uint32_t)__ram_start,
    (uint32_t)__ram_end,
    (uint32_t)&vcan_main,
    (uint32_t)&vcan_reply_hook,
    (uint32_t)&vcan_config,
    ((uint32_t)FIRMWARE_MAJOR << 16) | ((uint32_t)FIRMWARE_MINOR << 8) | FIRMWARE_PATCH,
    HCR_PROFILE,
};
