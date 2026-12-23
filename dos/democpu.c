/* democpu.c -- vendor, family and model by CPUID. 0 if there is no CPUID.
 *
 * Its own file because Watcom's inline assembler takes PUSHFD and CPUID only
 * at -5; the check below keeps CPUID off a chip that lacks it. The target is a
 * 486 or later, so the 386 registers need no check. No RDTSC, ever: it hangs
 * the Gateway under EMM386.
 */
#include "democpu.h"

int cpu_id(char *vendor13, unsigned *family, unsigned *model)
{
    unsigned long a = 0, b = 0, c = 0, d = 0, before = 0, after = 0;
    int i;

    _asm {
        pushfd
        pop eax
        mov before, eax
        xor eax, 200000h
        push eax
        popfd
        pushfd
        pop eax
        mov after, eax
        push dword ptr before
        popfd
    }
    if (!((before ^ after) & 0x200000UL))
        return 0;
    _asm {
        xor eax, eax
        cpuid
        mov b, ebx
        mov c, ecx
        mov d, edx
    }
    for (i = 0; i < 4; i++) {
        vendor13[i] = (char)(b >> (8 * i));
        vendor13[4 + i] = (char)(d >> (8 * i));
        vendor13[8 + i] = (char)(c >> (8 * i));
    }
    vendor13[12] = 0;
    _asm {
        mov eax, 1
        cpuid
        mov a, eax
    }
    *family = (unsigned)(a >> 8) & 15;
    *model = (unsigned)(a >> 4) & 15;
    return 1;
}
