// reply_tee.h
// A copy of every reply HCR sends, for the CAN host. HCR's reply sender is
// hooked (src/hw/hooks.S): each reply's text arrives here, is framed as HCR
// frames it on a serial port ('<' text '>' CR LF), and waits until the main
// loop hands it to the bridge port. A reply that doesn't fit whole is
// dropped whole, so the host never sees half of one.
#pragma once

#include <stddef.h>
#include <stdint.h>

#include <punder_can/byte_ring.h>

namespace vcan {

class ReplyTee {
public:
  ReplyTee(uint8_t *buf, uint16_t cap) : fRing(buf, cap) {}

  // One reply's text (without the brackets). False, counting it, when it
  // doesn't fit.
  bool onReply(const char *text, size_t len);

  // Up to `max` framed bytes from the front, without removing them; then
  // drop() what was taken.
  uint16_t peek(uint8_t *out, uint16_t max) const { return fRing.peek(out, max); }
  void drop(uint16_t n) { fRing.drop(n); }
  uint16_t pending() const { return fRing.size(); }

  uint32_t replies() const { return fReplies; }
  uint32_t dropped() const { return fDropped; }

private:
  punder_can::ByteRing fRing;
  uint32_t fReplies = 0;
  uint32_t fDropped = 0;
};

}  // namespace vcan
