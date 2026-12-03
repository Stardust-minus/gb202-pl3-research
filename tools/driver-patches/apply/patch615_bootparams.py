#!/usr/bin/env python3
# Insert a BF16 registry override for the two 615 FMC boot-param fields.
# Runs on the guest; edits the 615 driver source in place (idempotent).
import re, sys, shutil, os

P = "/root/src615/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
ANCHOR = "pGspFmcBootParams->bootGspRmParams.bScrubCbcSr = gpuRequiresCbcSrScrub_HAL(pGpu);"
MARK = "BF16: FMC case="

BLOCK = '''
    {
        NvU32 bf16Case = 0, bf16Val = 0;
        if (osReadRegistryDword(pGpu, "BF16FmcCase", &bf16Case) == NV_OK &&
            osReadRegistryDword(pGpu, "BF16FmcVal", &bf16Val) == NV_OK)
        {
            if ((bf16Case == 1) || (bf16Case == 3))
            {
                pGspFmcBootParams->bootGspRmParams.bIcuEnabled = (NvBool)bf16Val;
            }
            if ((bf16Case == 2) || (bf16Case == 3))
            {
                pGspFmcBootParams->bootGspRmParams.bScrubCbcSr = (NvBool)bf16Val;
            }
            NV_PRINTF(LEVEL_ERROR, "BF16: FMC case=%u val=%u icu=%u scrub=%u\\n",
                      bf16Case, bf16Val,
                      (NvU32)pGspFmcBootParams->bootGspRmParams.bIcuEnabled,
                      (NvU32)pGspFmcBootParams->bootGspRmParams.bScrubCbcSr);
        }
    }
'''

s = open(P).read()
if MARK in s:
    print("already patched")
    sys.exit(0)
i = s.find(ANCHOR)
if i < 0:
    print("anchor not found")
    sys.exit(1)
# require exactly one occurrence
if s.find(ANCHOR, i + 1) >= 0:
    print("anchor not unique")
    sys.exit(1)
if not os.path.exists(P + ".orig"):
    shutil.copy2(P, P + ".orig")
j = s.find("\n", i)
if j < 0:
    print("no newline after anchor")
    sys.exit(1)
s = s[:j+1] + BLOCK + s[j+1:]
open(P, "w").write(s)
print("patched", P)
