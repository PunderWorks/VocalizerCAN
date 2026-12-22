// flexcan3_bus.cpp
// The initialization follows the i.MX RT1060 reference manual's FlexCAN
// sequence, as PJRC's FlexCAN_T4 and NXP's SDK driver do it.
#include "hw/flexcan3_bus.h"

#include "core/can_timing.h"
#include "core/flexcan_frame.h"
#include "hw/imxrt_regs.h"

namespace vcan {

namespace {

// Message buffers with the legacy RX FIFO on and CTRL2 RFFN 0: the FIFO
// takes MB 0-5, its 8 ID filters MB 6-7. MB 8 is left inactive and MB 9
// transmits (errata ERR005829: the workaround below needs an inactive
// buffer as the first one after the FIFO).
constexpr int kReservedMb = 8;
constexpr int kTxMb = 9;
constexpr uint32_t kTxFlag = 1u << kTxMb;
constexpr uint8_t kIrqPriority = 128;  // the Teensy default; audio renders at 208

Flexcan3Bus *gInstance = nullptr;

void can3Isr() {
  if (gInstance) gInstance->onInterrupt();
}

void dsb() { __asm volatile("dsb" ::: "memory"); }

void maskIrq() {
  VCAN_NVIC_ICER(VCAN_IRQ_CAN3 >> 5) = 1u << (VCAN_IRQ_CAN3 & 31);
  dsb();
  __asm volatile("isb" ::: "memory");
}

void unmaskIrq() { VCAN_NVIC_ISER(VCAN_IRQ_CAN3 >> 5) = 1u << (VCAN_IRQ_CAN3 & 31); }

}  // namespace

void Flexcan3Bus::begin() {
  gInstance = this;

  // CAN clock root: PLL3 (480 MHz) / 8 = 60 MHz (CAN_CLK_SEL 0, PODF 0).
  VCAN_CCM_CSCMR2 = (VCAN_CCM_CSCMR2 & ~0x3FCu);
  VCAN_CCM_CCGR7 |= 0x3C0u;  // CAN3 and CAN3 serial clocks on

  VCAN_MUX_GPIO_EMC_36 = 0x19;  // pin 31: FLEXCAN3_TX (ALT9, SION)
  VCAN_PAD_GPIO_EMC_36 = 0x10B0;
  VCAN_MUX_GPIO_EMC_37 = 0x19;  // pin 30: FLEXCAN3_RX
  VCAN_PAD_GPIO_EMC_37 = 0x10B0;
  VCAN_CANFD_RX_SELECT_INPUT = 0;

  // Enable, soft reset, then freeze for configuration.
  VCAN_CAN3_MCR &= ~VCAN_MCR_MDIS;
  while (VCAN_CAN3_MCR & VCAN_MCR_LPM_ACK) {
  }
  VCAN_CAN3_MCR |= VCAN_MCR_SOFT_RST;
  while (VCAN_CAN3_MCR & VCAN_MCR_SOFT_RST) {
  }
  VCAN_CAN3_MCR |= VCAN_MCR_FRZ | VCAN_MCR_HALT;
  while (!(VCAN_CAN3_MCR & VCAN_MCR_FRZ_ACK)) {
  }

  // Classic CAN (FD off), no DMA, no self-reception, the legacy RX FIFO
  // with ID filter format A, global masks (IRMQ off), buffers up to kTxMb.
  uint32_t mcr = VCAN_CAN3_MCR;
  mcr &= ~(VCAN_MCR_FDEN | VCAN_MCR_DMA | VCAN_MCR_IRMQ | 0x300u /* IDAM */ | 0x7Fu /* MAXMB */);
  mcr |= VCAN_MCR_SRX_DIS | VCAN_MCR_RFEN | VCAN_MCR_MAXMB(kTxMb);
  VCAN_CAN3_MCR = mcr;

  // Timing from the CAN clock root (CLKSRC 0), automatic bus-off recovery,
  // one sample, lowest ID transmitted first, not listen-only.
  VCAN_CAN3_CTRL1 = kBusTiming.ctrl1();
  // RFFN 0 (8 filters), EACEN off (IDE always compared), MRP and RRS off.
  VCAN_CAN3_CTRL2 &= ~(0x0F000000u | (1u << 16) | (1u << 17) | (1u << 18));

  for (int i = 0; i < 16; i++) {
    volatile uint32_t *mb = VCAN_CAN3_MB(i);
    mb[0] = mb[1] = mb[2] = mb[3] = 0;
    VCAN_CAN3_RXIMR(i) = 0;
  }
  VCAN_CAN3_RXMGMASK = 0;
  VCAN_CAN3_RXFGMASK = 0;  // FIFO filters: no ID bits compared
  // The 8 FIFO filters, format A, in MB 6-7: IDE set, so every extended
  // frame passes and standard frames don't.
  volatile uint32_t *filters = VCAN_CAN3_MB(6);
  for (int i = 0; i < 8; i++) filters[i] = 1u << 30;

  VCAN_CAN3_MB(kReservedMb)[0] = VCAN_MB_CODE(VCAN_MB_CODE_TX_INACTIVE);
  VCAN_CAN3_MB(kTxMb)[0] = VCAN_MB_CODE(VCAN_MB_CODE_TX_INACTIVE);

  VCAN_CAN3_IFLAG1 = 0xFFFFFFFFu;
  VCAN_CAN3_IFLAG2 = 0xFFFFFFFFu;
  VCAN_CAN3_IMASK2 = 0;
  VCAN_CAN3_IMASK1 = VCAN_IFLAG1_FIFO_AVAILABLE | VCAN_IFLAG1_FIFO_OVERFLOW | kTxFlag;

  // HCR's vector table is in RAM (VTOR points at it): add ours.
  volatile uint32_t *vectors = (volatile uint32_t *)VCAN_SCB_VTOR;
  vectors[16 + VCAN_IRQ_CAN3] = (uint32_t)&can3Isr;
  dsb();
  VCAN_NVIC_IPR8(VCAN_IRQ_CAN3) = kIrqPriority;
  unmaskIrq();

  VCAN_CAN3_MCR &= ~(VCAN_MCR_FRZ | VCAN_MCR_HALT);
  while (VCAN_CAN3_MCR & VCAN_MCR_FRZ_ACK) {
  }
  while (VCAN_CAN3_MCR & VCAN_MCR_NOT_RDY) {
  }
  fStarted = true;
}

bool Flexcan3Bus::send(const CanardCANFrame &frame) {
  if (!fStarted) return false;
  if (!fTx.push(frame)) return false;
  maskIrq();
  if (!fTxBusy) loadNext();
  unmaskIrq();
  return true;
}

void Flexcan3Bus::loadNext() {
  CanardCANFrame f;
  MbWords w;
  while (fTx.pop(&f)) {
    if (!toMailbox(f, VCAN_MB_CODE_TX_DATA, &w)) continue;  // not a DroneCAN frame: drop it
    volatile uint32_t *mb = VCAN_CAN3_MB(kTxMb);
    VCAN_CAN3_IFLAG1 = kTxFlag;
    mb[0] = VCAN_MB_CODE(VCAN_MB_CODE_TX_INACTIVE);
    mb[1] = w.id;
    mb[2] = w.data[0];
    mb[3] = w.data[1];
    mb[0] = w.cs;
    // ERR005829: write the reserved buffer's inactive code twice.
    VCAN_CAN3_MB(kReservedMb)[0] = VCAN_MB_CODE(VCAN_MB_CODE_TX_INACTIVE);
    VCAN_CAN3_MB(kReservedMb)[0] = VCAN_MB_CODE(VCAN_MB_CODE_TX_INACTIVE);
    fTxBusy = true;
    return;
  }
  fTxBusy = false;
}

void Flexcan3Bus::onInterrupt() {
  uint32_t flags = VCAN_CAN3_IFLAG1;

  while (VCAN_CAN3_IFLAG1 & VCAN_IFLAG1_FIFO_AVAILABLE) {
    volatile uint32_t *out = VCAN_CAN3_MB(0);
    MbWords w = {out[0], out[1], {out[2], out[3]}};
    (void)VCAN_CAN3_RXFIR;
    (void)VCAN_CAN3_TIMER;  // unlocks the buffer, as NXP's SDK does after a FIFO read
    VCAN_CAN3_IFLAG1 = VCAN_IFLAG1_FIFO_AVAILABLE;  // releases the entry: the next one moves up
    CanardCANFrame f;
    if (fromMailbox(w, &f)) fRx.push(f);
  }
  if (flags & VCAN_IFLAG1_FIFO_OVERFLOW) {
    fFifoOverflows = fFifoOverflows + 1;
    VCAN_CAN3_IFLAG1 = VCAN_IFLAG1_FIFO_OVERFLOW;
  }
  if (flags & VCAN_IFLAG1_FIFO_WARNING) VCAN_CAN3_IFLAG1 = VCAN_IFLAG1_FIFO_WARNING;

  if (flags & kTxFlag) {
    VCAN_CAN3_IFLAG1 = kTxFlag;
    fSent = fSent + 1;
    loadNext();
  }
  dsb();  // the flag writes land before the interrupt returns (no re-entry)
}

Flexcan3Bus::State Flexcan3Bus::state() const {
  if (!fStarted) return State::kStopped;
  uint32_t flt = VCAN_ESR1_FLTCONF(VCAN_CAN3_ESR1);
  if (flt >= 2) return State::kBusOff;
  return flt == 1 ? State::kPassive : State::kActive;
}

uint8_t Flexcan3Bus::txErrors() const { return (uint8_t)(VCAN_CAN3_ECR & 0xFF); }
uint8_t Flexcan3Bus::rxErrors() const { return (uint8_t)((VCAN_CAN3_ECR >> 8) & 0xFF); }

}  // namespace vcan
