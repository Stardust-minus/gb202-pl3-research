#!/usr/bin/env python3
# Call kfspDumpDebugState once after a successful GSP-RM boot, gated by BF16Dump=1.
import sys
P = "/root/src615/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "BF16: healthy-state dump" in s:
    print("already patched")
    sys.exit(0)
ANCHOR = '''    NV_PRINTF(LEVEL_INFO, "GSP FW RM ready.\\n");

    return status;
'''
if s.count(ANCHOR) != 1:
    print("anchor count", s.count(ANCHOR))
    sys.exit(1)
REPL = '''    NV_PRINTF(LEVEL_INFO, "GSP FW RM ready.\\n");

    {
        NvU32 bf16Dump = 0;
        if (pKernelFsp != NULL &&
            osReadRegistryDword(pGpu, "BF16Dump", &bf16Dump) == NV_OK &&
            bf16Dump == 1 &&
            pKernelFsp->getProperty(pKernelFsp, PDB_PROP_KFSP_GSP_MODE_GSPRM))
        {
            NV_PRINTF(LEVEL_ERROR, "BF16: healthy-state dump\\n");
            kfspDumpDebugState_HAL(pGpu, pKernelFsp);
        }
    }

    return status;
'''
s = s.replace(ANCHOR, REPL, 1)
open(P, "w").write(s)
print("patched healthy-state dump")
