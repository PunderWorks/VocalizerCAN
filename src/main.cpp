// main.cpp
// Vocalizer CAN wrapper: the HCR vocalizer's own node on the PunderWorks CAN
// bus. HCR's firmware is closed, so this runs inside it: patch_hcr.py points
// HCR's main() at vcan_main() below and hooks HCR's reply sender. To the host
// (Amidala) the vocalizer is a serial bridge port with the HCR Vocalizer
// profile, as if it sat behind a DroidCANBridge: the host's bytes are framed
// as HCR frames serial input and run as HCR commands, and everything HCR
// replies goes back. HCR's own serial ports, USB and I2C are untouched.
//
// This file only wires the parts together. The logic is in src/core (tested
// natively) and PunderCAN, the hardware access in src/hw.
#include <string.h>

#include <punder_can/node_ids.h>
#include <punder_can/serial_bridge.h>
#include <punder_can/static_node.h>

#include "core/command_framer.h"
#include "core/command_pump.h"
#include "core/health.h"
#include "core/reply_tee.h"
#include "core/wrapper_config.h"
#include "hw/flexcan3_bus.h"
#include "hw/hcr.h"
#include "hw/imxrt_regs.h"
#include "version.h"

extern "C" {
extern uint32_t __data_start[], __data_end[], __data_load[], __bss_start[], __bss_end[];
extern void (*__init_array_start[])(void);
extern void (*__init_array_end[])(void);
extern const vcan::WrapperConfig vcan_config;  // hw/header.c; patch_hcr.py rewrites it
void vcan_main(void) __attribute__((noreturn, used));
void vcan_on_reply(void *self, const hcr::String *reply) __attribute__((used));
}

static_assert(VCAN_DEFAULT_NODE_ID == punder_can::node_ids::kVocalizer, "header.c default must be kVocalizer");

namespace {

// The node: a bridge's needs, with a larger pool (RAM is plentiful here).
typedef punder_can::StaticNode<4096, 16, 12, 4, 4, 8, 8> VocalizerNode;

constexpr uint32_t kMaxReply = 1024;  // longer is not a reply: ignore it

uint8_t gToHost[512];    // HCR replies, framed, for the host
uint8_t gToDevice[512];  // the host's bytes for HCR; its size is the credit window
uint8_t gTeeBuf[2048];   // replies waiting for the bridge port

vcan::WrapperConfig gConfig;
bool gConfigOk = false;

vcan::Flexcan3Bus gBus;
VocalizerNode gNode;
punder_can::SerialBridge gBridge;
vcan::VirtualUart gUart;
punder_can::SerialBridgePort gPort(0, gToHost, sizeof(gToHost), gToDevice, sizeof(gToDevice), gUart);
vcan::ReplyTee gTee(gTeeBuf, sizeof(gTeeBuf));
vcan::CommandFramer gFramer([](void *, char *token) { hcr::token(token); }, nullptr);
vcan::CommandPump gPump(gPort, gFramer, gTee);

// The patched settings, read through an opaque pointer so the compiler
// can't fold in the defaults it can see in header.c.
void loadConfig() {
  const vcan::WrapperConfig *p = &vcan_config;
  __asm volatile("" : "+r"(p));
  memcpy(&gConfig, p, sizeof(gConfig));
  gConfigOk = vcan::configValid(gConfig);
  if (!gConfigOk) {
    memset(&gConfig, 0, sizeof(gConfig));
    gConfig.magic = vcan::kConfigMagic;
    gConfig.layout = vcan::kConfigLayout;
    gConfig.nodeId = punder_can::node_ids::kVocalizer;
    strcpy(gConfig.label, "vocalizer");
  }
}

vcan::BusCondition busCondition() {
  switch (gBus.state()) {
    case vcan::Flexcan3Bus::State::kBusOff:
      return vcan::BusCondition::kBusOff;
    case vcan::Flexcan3Bus::State::kPassive:
      return vcan::BusCondition::kPassive;
    default:
      return vcan::BusCondition::kActive;
  }
}

void begin() {
  loadConfig();

  punder_can::Identity id;
  id.name = VCAN_NODE_NAME;
  id.swMajor = FIRMWARE_MAJOR;
  id.swMinor = FIRMWARE_MINOR;
  id.hwMajor = HW_MAJOR;
  id.hwMinor = HW_MINOR;
  uint32_t uid[2] = {VCAN_OCOTP_CFG0, VCAN_OCOTP_CFG1};  // the i.MX RT's 64-bit unique ID
  memcpy(id.uniqueId, uid, sizeof(uid));
  gNode.setIdentity(id);

  gBridge.attach(gNode);
  gBridge.add(gPort);
  gPort.setInfo(punder_can::serial::kProfileHcr, gConfig.label);

  gBus.begin();
  gNode.start(gConfig.nodeId, &gBus, hcr::millis());
}

void poll() {
  uint32_t now = hcr::millis();
  CanardCANFrame f;
  while (gBus.receive(&f)) gNode.onFrame(f, now);
  gPump.service(now);
  gBridge.tick(now);
  gNode.setHealth(vcan::vocalizerHealth(busCondition(), gConfigOk));
  gNode.tick(now);
}

}  // namespace

// HCR's start-up code has run (clocks, its data, its static objects) and
// called main(), which now jumps here. The wrapper's RAM is its own (the
// patch lowered HCR's heap limit below it), so set it up first.
void vcan_main(void) {
  memcpy(__data_start, __data_load, (size_t)((char *)__data_end - (char *)__data_start));
  memset(__bss_start, 0, (size_t)((char *)__bss_end - (char *)__bss_start));
  for (void (**f)(void) = __init_array_start; f < __init_array_end; f++) (*f)();

  hcr::setup();
  begin();
  for (;;) {
    hcr::loop();
    hcr::yield();
    poll();
  }
}

// From hooks.S, at the entry of HCR's reply sender: every reply HCR sends to
// its ports, whichever port (or CAN) asked.
void vcan_on_reply(void *, const hcr::String *reply) {
  if (!reply || !reply->data || reply->length > kMaxReply) return;
  gTee.onReply(reply->data, reply->length);
}
