#!/usr/bin/env python3
# Add magic/size/reserved override cases to the 615 FMC boot-param harness.
import sys, os

P = "/root/src615/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "bf16Case == 4" in s:
    print("already patched")
    sys.exit(0)

ANCHOR = '''            if ((bf16Case == 2) || (bf16Case == 3))
            {
                pGspFmcBootParams->bootGspRmParams.bScrubCbcSr = (NvBool)bf16Val;
            }
'''
if s.count(ANCHOR) != 1:
    print("anchor count", s.count(ANCHOR))
    sys.exit(1)

ADD = ANCHOR + '''            if (bf16Case == 4)
            {
                pGspFmcBootParams->size = (NvU16)bf16Val;
            }
            if (bf16Case == 5)
            {
                pGspFmcBootParams->magic = bf16Val;
            }
            if (bf16Case == 6)
            {
                pGspFmcBootParams->reserved0 = (NvU16)bf16Val;
            }
            NV_PRINTF(LEVEL_ERROR, "BF16: FMC magic=%08x size=%u\\n",
                      pGspFmcBootParams->magic, (NvU32)pGspFmcBootParams->size);
'''
s = s.replace(ANCHOR, ADD, 1)
open(P, "w").write(s)
print("patched magic/size cases")
