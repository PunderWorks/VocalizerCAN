// reply_tee.cpp
#include "core/reply_tee.h"

namespace vcan {

bool ReplyTee::onReply(const char *text, size_t len) {
  if (len + 4 > fRing.space()) {
    fDropped++;
    return false;
  }
  fRing.push((const uint8_t *)"<", 1);
  fRing.push((const uint8_t *)text, (uint16_t)len);
  fRing.push((const uint8_t *)">\r\n", 3);
  fReplies++;
  return true;
}

}  // namespace vcan
