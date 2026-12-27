/* Layout of game_code.so: one executable part, then one read-write part. Unwind tables are dropped (nothing unwinds through game code). */
PHDRS { text PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); dynamic PT_DYNAMIC FLAGS(6); }
SECTIONS {
    .text 0 : ALIGN(0x4000) { QUAD(0xcccccccccccccccc) *(.text .text.*) *(.plt .plt.*) } : text
    . = ALIGN(0x4000);
    .rodata : { *(.rodata .rodata.*) } : data
    .data.rel.ro : { *(.data.rel.ro .data.rel.ro.*) } : data
    .got : { *(.got) } : data
    .got.plt : { *(.got.plt) } : data
    .dynsym : { *(.dynsym) } : data
    .gnu.hash : { *(.gnu.hash) } : data
    .hash : { *(.hash) } : data
    .dynstr : { *(.dynstr) } : data
    .rela.dyn : { *(.rela.dyn) } : data
    .rela.plt : { *(.rela.plt) } : data
    .dynamic : { *(.dynamic) } : data : dynamic
    .data : { *(.data .data.*) } : data
    .bss : { *(.bss .bss.*) *(COMMON) } : data
    /DISCARD/ : { *(.eh_frame .eh_frame_hdr .comment .gnu.version* .note*) }
}
