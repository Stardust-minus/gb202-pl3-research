#!/usr/bin/env python3
# Diagnostic print at the 595 boot tail: registry key, FSP pointer, FRTS memdesc.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "BF16: frtsdiag" in s:
    print("already patched")
    sys.exit(0)
ANCHOR = '''    NV_PRINTF(LEVEL_INFO, "GSP FW RM ready.\\n");
'''
if s.count(ANCHOR) != 1:
    print("anchor count", s.count(ANCHOR))
    sys.exit(1)
BLOCK = '''    {
        NvU32 bf16Diag = 0;
        NV_STATUS bf16DiagRc = osReadRegistryDword(pGpu, "BF16DumpFrts", &bf16Diag);
        NV_PRINTF(LEVEL_ERROR, "BF16: frtsdiag rc=%x key=%u ksp=%llx md=%llx\\n",
                  bf16DiagRc, bf16Diag,
                  (unsigned long long)(NvUPtr)pKernelFsp,
                  (unsigned long long)(pKernelFsp != NULL ? (NvUPtr)pKernelFsp->pSysmemFrtsMemdesc : 0));
    }
'''
s = s.replace(ANCHOR, ANCHOR + BLOCK, 1)
open(P, "w").write(s)
print("patched frtsdiag")
