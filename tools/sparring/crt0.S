

    .section .init, "ax"
    .globl _start
_start:
    lis   1, 0x8170
    li    0, 0
    stwu  0, -64(1)
    mfmsr 3
    ori   3, 3, 0x2000
    mtmsr 3
    isync
    lis   3, __bss_start@ha
    addi  3, 3, __bss_start@l
    lis   4, __bss_end@ha
    addi  4, 4, __bss_end@l
1:  cmplw 3, 4
    bge   2f
    stw   0, 0(3)
    addi  3, 3, 4
    b     1b
2:  bl    main
3:  b     3b
