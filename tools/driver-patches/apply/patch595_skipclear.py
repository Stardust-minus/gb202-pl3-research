#!/usr/bin/env python3
# Allow BF16FrtsSkipClear=1 to skip kfspFrtsSysmemLocationClear_HAL in the release,
# avoiding the boot-cleanup GSP RPC that fails before the GSP is up.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/fsp/kern_fsp.c"
s = open(P).read()
if "BF16FrtsSkipClear" in s:
    print("already patched")
    sys.exit(0)
OLD = "        kfspFrtsSysmemLocationClear_HAL(pGpu, pKernelFsp);\n"
if s.count(OLD) != 1:
    print("clear anchor count", s.count(OLD))
    sys.exit(1)
NEW = '''        {
            NvU32 bf16SkipClear = 0;
            if (!(osReadRegistryDword(pGpu, "BF16FrtsSkipClear", &bf16SkipClear) == NV_OK &&
                  bf16SkipClear == 1))
            {
                kfspFrtsSysmemLocationClear_HAL(pGpu, pKernelFsp);
            }
        }
'''
s = s.replace(OLD, NEW, 1)
open(P, "w").write(s)
print("patched skip-clear")
