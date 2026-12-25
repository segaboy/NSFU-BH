/* SPDX-License-Identifier: Apache-2.0
 * Puts another program in the place of the one that the ST018 runs, and starts it. r0 says where it waits in the
 * 3DO's memory. This belongs to neither of them, because it has to stay while they change. It takes half a millisecond. */
__attribute__((section(".boot"),naked,noreturn))
void boot(void) {
    __asm__("mov r1,#0\n"
            "1:\tldmia r0!,{r2-r9}\n\t"
            "stmia r1!,{r2-r9}\n\t"
            "cmp r1,#0x3d00\n\t"  // STREETS_BYTES of board.h.
            "blo 1b\n\t"
            "add sp,r1,#0x2e0\n\t"  // STREETS_SWAP. The stack begins below this routine.
            "mov pc,#0");
}
