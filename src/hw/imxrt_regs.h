// imxrt_regs.h
// The few i.MX RT1062 registers the wrapper touches. The wrapper is built
// without the Teensy core (HCR's copy is already in flash), so these come
// from PJRC's cores/teensy4/imxrt.h (Teensyduino), address for address, and
// the i.MX RT1060 reference manual.
#pragma once

#include <stdint.h>

#define VCAN_REG32(addr) (*(volatile uint32_t *)(addr))

// CCM (imxrt.h IMXRT_CCM_ADDRESS 0x400FC000)
#define VCAN_CCM_CSCMR2 VCAN_REG32(0x400FC020)  // CAN_CLK_SEL bits 9-8, CAN_CLK_PODF bits 7-2
#define VCAN_CCM_CCGR7 VCAN_REG32(0x400FC084)   // CAN3 bits 7-6, CAN3_SERIAL bits 9-8

// IOMUXC (imxrt.h IMXRT_IOMUXC_ADDRESS 0x401F8000). Teensy 4.1 pin 31 is
// GPIO_EMC_36 and pin 30 GPIO_EMC_37 (core_pins.h CORE_PIN30/31_CONFIG);
// ALT9 is FLEXCAN3 TX and RX (as FlexCAN_T4 sets them: 0x19, pad 0x10B0).
#define VCAN_MUX_GPIO_EMC_36 VCAN_REG32(0x401F80A4)
#define VCAN_MUX_GPIO_EMC_37 VCAN_REG32(0x401F80A8)
#define VCAN_PAD_GPIO_EMC_36 VCAN_REG32(0x401F8294)
#define VCAN_PAD_GPIO_EMC_37 VCAN_REG32(0x401F8298)
#define VCAN_CANFD_RX_SELECT_INPUT VCAN_REG32(0x401F878C)  // 0: GPIO_EMC_37 ALT9

// OCOTP (imxrt.h HW_OCOTP_CFG0/CFG1): the chip's 64-bit unique ID.
#define VCAN_OCOTP_CFG0 VCAN_REG32(0x401F4410)
#define VCAN_OCOTP_CFG1 VCAN_REG32(0x401F4420)

// FLEXCAN3 (imxrt.h IMXRT_FLEXCAN3_ADDRESS 0x401D8000)
#define VCAN_CAN3_BASE 0x401D8000u
#define VCAN_CAN3_MCR VCAN_REG32(VCAN_CAN3_BASE + 0x000)
#define VCAN_CAN3_CTRL1 VCAN_REG32(VCAN_CAN3_BASE + 0x004)
#define VCAN_CAN3_TIMER VCAN_REG32(VCAN_CAN3_BASE + 0x008)
#define VCAN_CAN3_RXMGMASK VCAN_REG32(VCAN_CAN3_BASE + 0x010)
#define VCAN_CAN3_ECR VCAN_REG32(VCAN_CAN3_BASE + 0x01C)
#define VCAN_CAN3_ESR1 VCAN_REG32(VCAN_CAN3_BASE + 0x020)
#define VCAN_CAN3_IMASK2 VCAN_REG32(VCAN_CAN3_BASE + 0x024)
#define VCAN_CAN3_IMASK1 VCAN_REG32(VCAN_CAN3_BASE + 0x028)
#define VCAN_CAN3_IFLAG2 VCAN_REG32(VCAN_CAN3_BASE + 0x02C)
#define VCAN_CAN3_IFLAG1 VCAN_REG32(VCAN_CAN3_BASE + 0x030)
#define VCAN_CAN3_CTRL2 VCAN_REG32(VCAN_CAN3_BASE + 0x034)
#define VCAN_CAN3_RXFGMASK VCAN_REG32(VCAN_CAN3_BASE + 0x048)
#define VCAN_CAN3_RXFIR VCAN_REG32(VCAN_CAN3_BASE + 0x04C)
#define VCAN_CAN3_MB(n) ((volatile uint32_t *)(VCAN_CAN3_BASE + 0x080 + (n) * 0x10))  // CS, ID, data 0-3, data 4-7
#define VCAN_CAN3_RXIMR(n) VCAN_REG32(VCAN_CAN3_BASE + 0x880 + (n) * 4)

// MCR bits (FlexCAN_T4 imxrt_flexcan.h)
#define VCAN_MCR_MDIS 0x80000000u
#define VCAN_MCR_FRZ 0x40000000u
#define VCAN_MCR_RFEN 0x20000000u   // legacy RX FIFO
#define VCAN_MCR_HALT 0x10000000u
#define VCAN_MCR_NOT_RDY 0x08000000u
#define VCAN_MCR_SOFT_RST 0x02000000u
#define VCAN_MCR_FRZ_ACK 0x01000000u
#define VCAN_MCR_LPM_ACK 0x00100000u
#define VCAN_MCR_SRX_DIS 0x00020000u
#define VCAN_MCR_IRMQ 0x00010000u
#define VCAN_MCR_FDEN 0x00000800u
#define VCAN_MCR_DMA 0x00008000u
#define VCAN_MCR_MAXMB(n) ((uint32_t)(n) & 0x7F)

// ESR1 FLTCONF (bits 5-4): 0 active, 1 passive, 2-3 bus off.
#define VCAN_ESR1_FLTCONF(esr) (((esr) >> 4) & 3u)

// Message buffer CS word
#define VCAN_MB_CODE(c) ((uint32_t)(c) << 24)
#define VCAN_MB_CODE_OF(cs) (((cs) >> 24) & 0xFu)
#define VCAN_MB_SRR 0x00400000u
#define VCAN_MB_IDE 0x00200000u
#define VCAN_MB_RTR 0x00100000u
#define VCAN_MB_DLC(n) ((uint32_t)(n) << 16)
#define VCAN_MB_DLC_OF(cs) (((cs) >> 16) & 0xFu)
#define VCAN_MB_CODE_TX_INACTIVE 0x8u
#define VCAN_MB_CODE_TX_DATA 0xCu

// Legacy RX FIFO flags in IFLAG1/IMASK1
#define VCAN_IFLAG1_FIFO_AVAILABLE (1u << 5)
#define VCAN_IFLAG1_FIFO_WARNING (1u << 6)
#define VCAN_IFLAG1_FIFO_OVERFLOW (1u << 7)

// Cortex-M7 system registers
#define VCAN_SCB_VTOR VCAN_REG32(0xE000ED08)
#define VCAN_NVIC_ISER(n) VCAN_REG32(0xE000E100 + 4 * (n))
#define VCAN_NVIC_ICER(n) VCAN_REG32(0xE000E180 + 4 * (n))
#define VCAN_NVIC_IPR8(irq) (*(volatile uint8_t *)(0xE000E400 + (irq)))

#define VCAN_IRQ_CAN3 154  // imxrt.h IRQ_CAN3
