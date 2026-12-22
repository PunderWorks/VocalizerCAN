/* hooks.S
 * The entry of HCR's reply sender is patched (scripts/firmware/patch_hcr.py)
 * into a jump here. This passes the reply to vcan_on_reply(), then runs the
 * instructions the jump overwrote and carries on in HCR's code after them.
 * The profile records those instructions (HCR_REPLY_DISPLACED, halfwords),
 * and the profile check refuses any that depend on where they run.
 *
 * At the hooked entry r0 is HCR's `this` and r1 its const std::string *.
 * Everything a caller may rely on across a call is kept: r0-r3 and lr are
 * restored before the original instructions run, ip with them.
 */
  .syntax unified
  .thumb

  .section .text.vcan_reply_hook, "ax", %progbits
  .balign 4
  .global vcan_reply_hook
  .type vcan_reply_hook, %function
  .thumb_func
vcan_reply_hook:
  push {r0-r3, ip, lr}          /* six words: sp stays 8-byte aligned */
  bl vcan_on_reply
  pop {r0-r3, ip, lr}
  .hword HCR_REPLY_DISPLACED
  ldr.w pc, 1f                  /* to HCR, after the overwritten instructions */
  .balign 4
1:
  .word HCR_REPLY_RESUME | 1
  .size vcan_reply_hook, . - vcan_reply_hook
