// flexcan_frame.h
// libcanard frames to and from FlexCAN message buffer words. A message
// buffer is four words: CS (code, SRR, IDE, RTR, DLC), ID (the 29-bit
// extended ID in bits 28-0) and two data words, each holding four bytes
// most significant first (data[0] in bits 31-24 of the first word).
#pragma once

#include <stdint.h>

#include <canard.h>

namespace vcan {

struct MbWords {
  uint32_t cs;
  uint32_t id;
  uint32_t data[2];
};

// The words to load into a transmit buffer for `f`, with `code` as the CS
// code (the transmit code, 0xC). Only extended data frames are sent: false
// for anything else, or more than 8 bytes.
bool toMailbox(const CanardCANFrame &f, uint8_t code, MbWords *out);

// The frame a received buffer holds. False (skip it) unless it is an
// extended data frame: DroneCAN uses nothing else. A DLC over 8 (classic
// CAN allows 9-15 to mean 8) reads as 8.
bool fromMailbox(const MbWords &mb, CanardCANFrame *out);

}  // namespace vcan
