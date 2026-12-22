// flexcan3_bus.h
// PunderCAN's CanBus over the Teensy 4.1's FLEXCAN3 (pin 30 RX, pin 31 TX
// to the TCAN334G), in classic CAN mode at the bus timing in
// core/can_timing.h. A thin adapter: frame packing is core/flexcan_frame.h
// and the queues are core/frame_ring.h, both covered by native tests.
//
// Receive: the legacy RX FIFO (6 frames, about 800 us at 1 Mbit/s) accepts
// every extended frame; its interrupt empties it into a 256-frame ring at
// once, so a loop() busy building a vocalization or an audio render (a lower
// priority interrupt) doesn't lose frames.
//
// Transmit: one message buffer, fed in order from a short ring by the
// transmit-complete interrupt. DroneCAN sends every frame of a multi-frame
// transfer with the same CAN ID, and FlexCAN picks the lowest-numbered buffer
// among equal IDs, so several transmit buffers could send them out of order.
// The ring is short so libcanard's own priority queue keeps the rest.
#pragma once

#include <canard.h>
#include <punder_can/types.h>

#include "core/frame_ring.h"

namespace vcan {

class Flexcan3Bus : public punder_can::CanBus {
public:
  enum class State : uint8_t { kStopped, kActive, kPassive, kBusOff };

  // Clocks, pins, controller and its interrupt. Call once.
  void begin();

  // Non-blocking: false when the transmit ring is full (the node offers the
  // frame again on its next flush).
  bool send(const CanardCANFrame &frame) override;

  // The next received frame, if any.
  bool receive(CanardCANFrame *frame) { return fRx.pop(frame); }

  // Reads the controller's error state. Bus-off recovery is the
  // controller's own (CTRL1 BOFFREC clear: automatic, after 128 x 11
  // recessive bits).
  State state() const;
  uint8_t txErrors() const;
  uint8_t rxErrors() const;
  uint32_t rxDropped() const { return fRx.dropped(); }
  uint32_t fifoOverflows() const { return fFifoOverflows; }
  uint32_t framesSent() const { return fSent; }

  // FLEXCAN3's interrupt.
  void onInterrupt();

private:
  void loadNext();  // with the CAN interrupt masked or from it

  FrameRing<256> fRx;
  FrameRing<8> fTx;
  volatile bool fTxBusy = false;
  volatile uint32_t fFifoOverflows = 0;
  volatile uint32_t fSent = 0;
  bool fStarted = false;
};

}  // namespace vcan
