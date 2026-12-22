// command_pump.cpp
#include "core/command_pump.h"

namespace vcan {

uint8_t VirtualUart::apply(uint32_t baud, uint8_t format, uint32_t *actualBaud) {
  if (baud != 0 && (baud < kMinBaud || baud > kMaxBaud)) {
    *actualBaud = fBaud;
    return punder_can::serial::kResultBadBaud;
  }
  if (baud != 0) fBaud = baud;
  fFormat = format;
  *actualBaud = fBaud;
  return punder_can::serial::kResultOk;
}

void CommandPump::service(uint32_t nowMs) {
  uint8_t buf[kChunk];

  // Host to HCR. A token can make HCR reply, which lands in the tee below.
  uint16_t n;
  while ((n = fPort.nextUartTx(buf, sizeof(buf))) > 0) fFramer.push(buf, n);

  // HCR to host. With no host the replies have nowhere to go: drop them, so
  // the next host doesn't get stale ones. With a host, hand over what its
  // buffer takes and keep the rest for the next loop.
  while (fTee.pending() > 0) {
    if (fPort.host() == 0) {
      fRepliesDiscarded += fTee.pending();
      fTee.drop(fTee.pending());
      break;
    }
    n = fTee.peek(buf, sizeof(buf));
    uint16_t kept = fPort.onUartRx(buf, n, nowMs);
    fTee.drop(kept);
    if (kept < n) break;
  }
}

}  // namespace vcan
