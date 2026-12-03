#!/usr/bin/env python3
# Replace the polling probe with a fixed-delay one: sleep 80 ms after each
# setup call (after the FSP's second GFWI write), map the current buffer,
# tamper once, write status words, exit. Avoids holding stale mappings.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "FRTS delayprobe" in s:
    print("already patched")
    sys.exit(0)

start = s.find("static int bf16_frts_fn(void *data)")
if start < 0:
    print("function not found"); sys.exit(1)
end = s.find("\n#define RISCV_BR_ADDR_ALIGNMENT", start)
if end < 0:
    print("end anchor not found"); sys.exit(1)

NEWFUNC = '''static int bf16_frts_fn(void *data)
{
    struct bf16_frts_arg *a = (struct bf16_frts_arg *)data;
    NvU8 *va;
    NvU32 *dw;
    osDelayUs(80000);
    if (a->pFsp == NULL || a->pFsp->pSysmemFrtsMemdesc == NULL)
    {
        NV_PRINTF(LEVEL_ERROR, "BF16: FRTS delayprobe skip (no memdesc)\\n");
        return 0;
    }
    va = (NvU8 *)memdescGetKernelMapping(a->pFsp->pSysmemFrtsMemdesc);
    if (va == NULL)
    {
        NV_PRINTF(LEVEL_ERROR, "BF16: FRTS delayprobe skip (no mapping)\\n");
        return 0;
    }
    if (!(va[0] == 'G' && va[1] == 'F' && va[2] == 'W' && va[3] == 'I'))
    {
        NV_PRINTF(LEVEL_ERROR, "BF16: FRTS delayprobe no GFWI (%02x %02x %02x %02x)\\n",
                  va[0], va[1], va[2], va[3]);
        return 0;
    }
    dw = (NvU32 *)va;
    dw[0x80000 / 4] = 0xBF16BEEFu;
    dw[0x80004 / 4] = 80000u;
    va[0x3439] = '7';
    dw[0x80008 / 4] = 0xBF16A55Au;
    dw[0x8000c / 4] = (NvU32)va[0x3439];
    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS delayprobe tampered 0x3439 -> %02x ver=%02x\\n",
              va[0x3439], va[0x3431]);
    return 0;
}
'''
s = s[:start] + NEWFUNC + s[end:]

# limit launches to 2
OLD = "        if (bf16_frts_launches < 4)"
NEW = "        if (bf16_frts_launches < 2)"
if s.count(OLD) != 1:
    print("launch limit anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

open(P, "w").write(s)
print("patched delayprobe")
