// command_pump.h
// The vocalizer's side of its serial bridge port. On DroidCANBridge the port
// sits in front of a UART; here the "device" is HCR itself: the host's bytes
// go through the CommandFramer to HCR's token processor, and HCR's replies
// (from the ReplyTee) go back to the host. To the host (Amidala) this looks
// like a DroidCANBridge with an HCR Vocalizer on its UART.
#pragma once

#include <stdint.h>

#include <punder_can/serial_bridge.h>

#include "core/command_framer.h"
#include "core/reply_tee.h"

namespace vcan {

// There is no UART: a host may set any rate and format the protocol allows;
// they are reported back and change nothing. Starts at HCR's own default
// (Config.txt BaudRate=9600, 8N1).
class VirtualUart : public punder_can::UartControl {
public:
  static constexpr uint32_t kMinBaud = 1200;
  static constexpr uint32_t kMaxBaud = 1000000;

  uint8_t apply(uint32_t baud, uint8_t format, uint32_t *actualBaud) override;
  uint32_t baud() const override { return fBaud; }
  uint8_t format() const override { return fFormat; }

private:
  uint32_t fBaud = 9600;
  uint8_t fFormat = punder_can::serial::kFormat8N1;
};

class CommandPump {
public:
  static constexpr uint16_t kChunk = 64;

  CommandPump(punder_can::SerialBridgePort &port, CommandFramer &framer, ReplyTee &tee)
      : fPort(port), fFramer(framer), fTee(tee) {}

  // Call every main loop, from the same context as HCR's loop(): the host's
  // bytes run HCR commands from here.
  void service(uint32_t nowMs);

  uint32_t repliesDiscarded() const { return fRepliesDiscarded; }

private:
  punder_can::SerialBridgePort &fPort;
  CommandFramer &fFramer;
  ReplyTee &fTee;
  uint32_t fRepliesDiscarded = 0;  // bytes, while no host had the port
};

}  // namespace vcan
