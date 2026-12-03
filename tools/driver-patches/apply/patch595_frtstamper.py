#!/usr/bin/env python3
# Tamper the vBIOS version string in the FRTS sysmem copy as soon as GFWI appears.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "FRTS tampered" in s:
    print("already patched")
    sys.exit(0)
OLD = '''                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS GFWI seen i=%d ms=%d ver=%02x\\n",
                          i, i / 10, va[0x3431]);
                break;
'''
NEW = '''                va[0x3439] = '7';
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS tampered 0x3439 -> %02x\\n", va[0x3439]);
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS GFWI seen i=%d ms=%d ver=%02x\\n",
                          i, i / 10, va[0x3431]);
                break;
'''
if s.count(OLD) != 1:
    print("anchor count", s.count(OLD))
    sys.exit(1)
s = s.replace(OLD, NEW, 1)
open(P, "w").write(s)
print("patched FRTS version tamper")
