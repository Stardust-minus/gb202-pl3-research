#!/usr/bin/env python3
# Dump the FRTS sysmem buffer in kfspReleaseProxyImage_IMPL before it is freed.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/fsp/kern_fsp.c"
s = open(P).read()
if "BF16: FRTS sysmem" in s:
    print("already patched")
    sys.exit(0)
ANCHOR = '''    if (pKernelFsp->pSysmemFrtsMemdesc != NULL)
    {
        kfspFrtsSysmemLocationClear_HAL(pGpu, pKernelFsp);
'''
if s.count(ANCHOR) != 1:
    print("anchor count", s.count(ANCHOR))
    sys.exit(1)
BLOCK = '''    if (pKernelFsp->pSysmemFrtsMemdesc != NULL)
    {
        {
            NvU32 bf16DumpFrts = 0;
            if (osReadRegistryDword(pGpu, "BF16DumpFrts", &bf16DumpFrts) == NV_OK &&
                bf16DumpFrts == 1)
            {
                NvU8 *bf16Va = (NvU8 *)memdescGetKernelMapping(pKernelFsp->pSysmemFrtsMemdesc);
                if (bf16Va != NULL)
                {
                    NvU32 bf16I, bf16Nz = 0;
                    NvU64 bf16H = 1469598103934665603ULL;
                    NvU32 *bf16Dw = (NvU32 *)bf16Va;
                    for (bf16I = 0; bf16I < 0x1000; bf16I++)
                    {
                        if (bf16Va[bf16I]) bf16Nz++;
                        bf16H = (bf16H ^ bf16Va[bf16I]) * 1099511628211ULL;
                    }
                    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS sysmem nz=%u/4096 hash=%llx\\n",
                              bf16Nz, (unsigned long long)bf16H);
                    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS d0-15: %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x\\n",
                              bf16Dw[0], bf16Dw[1], bf16Dw[2], bf16Dw[3],
                              bf16Dw[4], bf16Dw[5], bf16Dw[6], bf16Dw[7],
                              bf16Dw[8], bf16Dw[9], bf16Dw[10], bf16Dw[11],
                              bf16Dw[12], bf16Dw[13], bf16Dw[14], bf16Dw[15]);
                    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS d16-31: %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x\\n",
                              bf16Dw[16], bf16Dw[17], bf16Dw[18], bf16Dw[19],
                              bf16Dw[20], bf16Dw[21], bf16Dw[22], bf16Dw[23],
                              bf16Dw[24], bf16Dw[25], bf16Dw[26], bf16Dw[27],
                              bf16Dw[28], bf16Dw[29], bf16Dw[30], bf16Dw[31]);
                }
            }
        }
        kfspFrtsSysmemLocationClear_HAL(pGpu, pKernelFsp);
'''
s = s.replace(ANCHOR, BLOCK, 1)
open(P, "w").write(s)
print("patched FRTS dump in release")
