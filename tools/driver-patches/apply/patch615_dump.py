#!/usr/bin/env python3
# Call kfspDumpDebugState on the FMC error branch so the 615 driver issues the
# FSP DMEM-log download command (0x06) and prints the result to dmesg.
import sys

P = "/root/src615/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "BF16: dump on FMC error" in s:
    print("already patched")
    sys.exit(0)

ANCHOR = '''    else if (gpuCheckGspFmcErrorCode_HAL(pGpu))
    {
        gpuReportGspFmcErrorCode_HAL(pGpu);
        return NV_ERR_NOT_READY;
    }
'''
if s.count(ANCHOR) != 1:
    print("anchor count", s.count(ANCHOR))
    sys.exit(1)

REPL = '''    else if (gpuCheckGspFmcErrorCode_HAL(pGpu))
    {
        gpuReportGspFmcErrorCode_HAL(pGpu);
        /* BF16: dump on FMC error */
        if (pKernelFsp != NULL && pKernelFsp->getProperty(pKernelFsp, PDB_PROP_KFSP_GSP_MODE_GSPRM))
        {
            kfspDumpDebugState_HAL(pGpu, pKernelFsp);
        }
        return NV_ERR_NOT_READY;
    }
'''
s = s.replace(ANCHOR, REPL, 1)
open(P, "w").write(s)
print("patched dump on FMC error")
