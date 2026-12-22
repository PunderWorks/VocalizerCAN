// version.h
// The wrapper firmware's version (GetNodeInfo's software version, and the
// blob header the patcher reads).
#pragma once

#define FIRMWARE_MAJOR 0
#define FIRMWARE_MINOR 1
#define FIRMWARE_PATCH 0

#define VCAN_NODE_NAME "com.punderworks.vocalizercan"
#define HW_MAJOR 1
#define HW_MINOR 0

// The default node ID, until patch_hcr.py writes one: PunderCAN's
// node_ids::kVocalizer (main.cpp checks they match). Defined here for
// header.c, which is C.
#define VCAN_DEFAULT_NODE_ID 50
