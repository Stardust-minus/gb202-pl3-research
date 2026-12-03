#!/usr/bin/env python3
# Add a gspRmDescSize override case (7) to force an FMC parser error and trigger
# kfspDumpDebugState_GB100 (which issues the 615 FSP DMEM-log command 0x06).
import sys

P = "/root/src615/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "bf16Case == 7" in s:
    print("already patched")
    sys.exit(0)

ANCHOR = '''            if (bf16Case == 6)
            {
                pGspFmcBootParams->reserved0 = (NvU16)bf16Val;
            }
'''
if s.count(ANCHOR) != 1:
    print("anchor count", s.count(ANCHOR))
    sys.exit(1)

ADD = ANCHOR + '''            if (bf16Case == 7)
            {
                pGspFmcBootParams->bootGspRmParams.gspRmDescSize = bf16Val;
            }
'''
s = s.replace(ANCHOR, ADD, 1)

PRINT_ANCHOR = '''            NV_PRINTF(LEVEL_ERROR, "BF16: FMC magic=%08x size=%u\\n",
                      pGspFmcBootParams->magic, (NvU32)pGspFmcBootParams->size);
'''
if s.count(PRINT_ANCHOR) != 1:
    print("print anchor count", s.count(PRINT_ANCHOR))
    sys.exit(1)

PRINT_ADD = PRINT_ANCHOR + '''            NV_PRINTF(LEVEL_ERROR, "BF16: FMC descSize=0x%x descOff=0x%llx target=%u\\n",
                      pGspFmcBootParams->bootGspRmParams.gspRmDescSize,
                      (unsigned long long)pGspFmcBootParams->bootGspRmParams.gspRmDescOffset,
                      (NvU32)pGspFmcBootParams->bootGspRmParams.target);
'''
s = s.replace(PRINT_ANCHOR, PRINT_ADD, 1)
open(P, "w").write(s)
print("patched descSize case")
