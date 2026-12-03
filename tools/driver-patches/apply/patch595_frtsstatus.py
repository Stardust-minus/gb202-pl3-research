#!/usr/bin/env python3
# Robust FRTS probe: unconditional launch + status words at buffer offset 0x80000
# (survive dmesg ring-buffer wrap), and print them in the boot-tail dump.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "BF16: FRTS status" in s:
    print("already patched")
    sys.exit(0)

# 1) probe: add started flag and status writes
OLD = '''    NvU8 *va = NULL;
    int i;
    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe start\\n");
'''
NEW = '''    NvU8 *va = NULL;
    int i;
    int started = 0;
    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe start\\n");
'''
if s.count(OLD) != 1:
    print("probe start anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '''            va = (NvU8 *)memdescGetKernelMapping(a->pFsp->pSysmemFrtsMemdesc);
'''
NEW = OLD + '''            if (va != NULL && !started)
            {
                started = 1;
                ((NvU32 *)va)[0x80000 / 4] = 0xBF16BEEFu;
            }
'''
if s.count(OLD) != 1:
    print("mapping anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '''                va[0x3439] = '7';
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS tampered 0x3439 -> %02x\\n", va[0x3439]);
'''
NEW = '''                ((NvU32 *)va)[0x80004 / 4] = (NvU32)i;
                va[0x3439] = '7';
                ((NvU32 *)va)[0x80008 / 4] = 0xBF16A55Au;
                ((NvU32 *)va)[0x8000c / 4] = (NvU32)va[0x3439];
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS tampered 0x3439 -> %02x\\n", va[0x3439]);
'''
if s.count(OLD) != 1:
    print("tamper anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '''    if (i == 100000)
    {
        NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe timeout va=%llx\\n",
'''
NEW = '''    if (i == 100000)
    {
        if (va != NULL) ((NvU32 *)va)[0x80004 / 4] = 0xFFFFFFFFu;
        NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe timeout va=%llx\\n",
'''
if s.count(OLD) != 1:
    print("timeout anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

# 2) unconditional launch
OLD = '''    {
        NvU32 bf16Probe = 0;
        if (osReadRegistryDword(pGpu, "BF16FrtsProbe", &bf16Probe) == NV_OK &&
            bf16Probe == 1 && !bf16_frts_started)
        {
'''
NEW = '''    {
        if (!bf16_frts_started)
        {
'''
if s.count(OLD) != 1:
    print("launch anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

# 3) boot-tail status print
OLD = '''                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS va=%llx pa=%llx\\n",
                          (unsigned long long)(NvUPtr)bf16Va,
                          (unsigned long long)memdescGetPhysAddr(pKernelFsp->pSysmemFrtsMemdesc, AT_GPU, 0));
'''
NEW = OLD + '''                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS status %08x %08x %08x %08x\\n",
                          ((NvU32 *)bf16Va)[0x80000 / 4], ((NvU32 *)bf16Va)[0x80004 / 4],
                          ((NvU32 *)bf16Va)[0x80008 / 4], ((NvU32 *)bf16Va)[0x8000c / 4]);
'''
if s.count(OLD) != 1:
    print("va anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

open(P, "w").write(s)
print("patched FRTS status/probe")
