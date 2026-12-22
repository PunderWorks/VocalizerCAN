// frame_ring.h
// A fixed ring of CAN frames between an interrupt and the main loop, used
// both ways: received frames (the CAN interrupt produces, the loop consumes)
// and frames to send (the loop produces, the TX-complete interrupt consumes).
// The design of DroidCANBridge's core/frame_ring.h, with 16-bit indices.
//
// Single producer, single consumer, single core: the producer writes only
// fHead and the consumer only fTail, each after its slot is complete, so no
// lock is needed. Indices wrap naturally; Capacity must be a power of two no
// larger than 32768.
#pragma once

#include <stdint.h>

#include <canard.h>

namespace vcan {

template <uint16_t Capacity>
class FrameRing {
  static_assert(Capacity >= 2 && Capacity <= 32768 && (Capacity & (Capacity - 1)) == 0,
                "Capacity must be a power of two, 2-32768");

public:
  // Producer. False, counting the frame as dropped, when full.
  bool push(const CanardCANFrame &f) {
    uint16_t head = fHead;
    if ((uint16_t)(head - fTail) >= Capacity) {
      fDropped = fDropped + 1;
      return false;
    }
    fFrames[head & (Capacity - 1)] = f;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    fHead = (uint16_t)(head + 1);
    return true;
  }

  // Consumer. False when empty.
  bool pop(CanardCANFrame *out) {
    uint16_t tail = fTail;
    if (tail == fHead) return false;
    __atomic_thread_fence(__ATOMIC_ACQUIRE);
    *out = fFrames[tail & (Capacity - 1)];
    fTail = (uint16_t)(tail + 1);
    return true;
  }

  uint16_t size() const { return (uint16_t)(fHead - fTail); }
  bool full() const { return size() >= Capacity; }
  uint32_t dropped() const { return fDropped; }

private:
  CanardCANFrame fFrames[Capacity];
  volatile uint16_t fHead = 0;
  volatile uint16_t fTail = 0;
  volatile uint32_t fDropped = 0;
};

}  // namespace vcan
