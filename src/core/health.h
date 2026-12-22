// health.h
// The vocalizer's NodeStatus health. Warning when the patched-in settings
// were unusable (it runs on the defaults: node 50, label "vocalizer") or the
// controller is error passive; error while it is bus-off (reported once it
// is back on).
#pragma once

#include <stdint.h>

#include <uavcan.protocol.NodeStatus.h>

namespace vcan {

enum class BusCondition : uint8_t { kActive, kPassive, kBusOff };

inline uint8_t vocalizerHealth(BusCondition bus, bool configOk) {
  if (bus == BusCondition::kBusOff) return UAVCAN_PROTOCOL_NODESTATUS_HEALTH_ERROR;
  if (bus == BusCondition::kPassive || !configOk) return UAVCAN_PROTOCOL_NODESTATUS_HEALTH_WARNING;
  return UAVCAN_PROTOCOL_NODESTATUS_HEALTH_OK;
}

}  // namespace vcan
