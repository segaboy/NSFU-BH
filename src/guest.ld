ENTRY(boot)
SECTIONS {
    . = DEFINED(origin) ? origin : 0;
    .text : { KEEP(*(.boot)) *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    .bss (NOLOAD) : { . = ALIGN(4); bss_start = .; *(.bss*) *(COMMON) . = ALIGN(4); bss_end = .; }
    ASSERT(. <= budget, "firmware exceeds private memory")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
}
