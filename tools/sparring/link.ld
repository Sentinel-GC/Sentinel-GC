
ENTRY(_start)
SECTIONS {
    . = 0x80003100;
    .init   : { KEEP(*(.init)) }
    .text   : { *(.text .text.*) }
    .rodata : { *(.rodata .rodata.* .sdata2 .sdata2.*) }
    .data   : { *(.data .data.* .sdata .sdata.*) }
    . = ALIGN(32);
    __bss_start = .;
    .bss    : { *(.bss .bss.* .sbss .sbss.* COMMON) }
    . = ALIGN(32);
    __bss_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame) *(.note*) }
}
