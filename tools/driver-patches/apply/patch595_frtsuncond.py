#!/usr/bin/env python3
# Make the FRTS release dump unconditional (registry may not be ready that early).
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/fsp/kern_fsp.c"
s = open(P).read()
if "BF16: FRTS release key=" in s:
    print("already patched")
    sys.exit(0)
OLD = '''            NvU32 bf16DumpFrts = 0;
            if (osReadRegistryDword(pGpu, "BF16DumpFrts", &bf16DumpFrts) == NV_OK &&
                bf16DumpFrts == 1)
            {
'''
NEW = '''            NvU32 bf16DumpFrts = 0;
            (void)osReadRegistryDword(pGpu, "BF16DumpFrts", &bf16DumpFrts);
            NV_PRINTF(LEVEL_ERROR, "BF16: FRTS release key=%u md=%llx\\n",
                      bf16DumpFrts,
                      (unsigned long long)(NvUPtr)pKernelFsp->pSysmemFrtsMemdesc);
            {
'''
if s.count(OLD) != 1:
    print("anchor count", s.count(OLD))
    sys.exit(1)
s = s.replace(OLD, NEW, 1)
open(P, "w").write(s)
print("patched unconditional release dump")
