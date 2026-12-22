/* wrapper.ld
 * The wrapper's own image, spliced into HCR's firmware by
 * scripts/firmware/patch_hcr.py. It runs from flash (XIP: HCR's MPU setup
 * makes flash executable and OCRAM not) and keeps its data in the top 32 KB
 * of OCRAM, which the patch takes off HCR's heap. Nothing here is copied by
 * HCR's start-up code: vcan_main() sets up .data and .bss itself.
 *
 * FLASH ends at 0x607C0000, where the Teensy 4.1's EEPROM emulation starts.
 * The patcher checks HCR's image ends below FLASH's origin.
 */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x60700000, LENGTH = 0xC0000
  RAM (rw)   : ORIGIN = 0x20278000, LENGTH = 0x8000
}

ENTRY(vcan_main)

SECTIONS
{
  .text :
  {
    KEEP(*(.vcan_header))       /* first: patch_hcr.py reads it at FLASH's origin */
    *(.text*)
    *(.rodata*)
    . = ALIGN(4);
    __init_array_start = .;
    KEEP(*(.preinit_array*))
    KEEP(*(SORT(.init_array.*)))
    KEEP(*(.init_array*))
    __init_array_end = .;
    . = ALIGN(4);
  } > FLASH

  .ARM.exidx :
  {
    *(.ARM.exidx* .gnu.linkonce.armexidx.*)
  } > FLASH

  .data :
  {
    . = ALIGN(4);
    __data_start = .;
    *(.data*)
    . = ALIGN(4);
    __data_end = .;
  } > RAM AT > FLASH
  __data_load = LOADADDR(.data);

  .bss (NOLOAD) :
  {
    . = ALIGN(4);
    __bss_start = .;
    *(.bss*)
    *(COMMON)
    . = ALIGN(4);
    __bss_end = .;
  } > RAM

  __blob_end = LOADADDR(.data) + SIZEOF(.data);
  __ram_start = ORIGIN(RAM);
  __ram_end = ORIGIN(RAM) + LENGTH(RAM);
}
