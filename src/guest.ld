ENTRY(boot)
SECTIONS {
    .text 0 : { KEEP(*(.boot)) *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    .bss (NOLOAD) : { *(.bss*) *(COMMON) }
    ASSERT(. <= budget, "firmware exceeds private memory")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
}
