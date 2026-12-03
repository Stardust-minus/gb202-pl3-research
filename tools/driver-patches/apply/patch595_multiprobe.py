#!/usr/bin/env python3
# Launch a probe thread on each kgspSetupGspFmcArgs call (up to 4), and exit
# right after the tamper so the thread never touches a replaced/freed mapping.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "bf16_frts_launches" in s:
    print("already patched")
    sys.exit(0)

# declarations
OLD = "static int bf16_frts_started;\n"
NEW = "static int bf16_frts_launches;\n"
if s.count(OLD) != 1:
    print("decl anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

# launch condition
OLD = '''        if (!bf16_frts_started)
        {
            bf16_frts_started = 1;
'''
NEW = '''        if (bf16_frts_launches < 4)
        {
            bf16_frts_launches++;
'''
if s.count(OLD) != 1:
    print("launch anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

# remove the 3s watch loop (UAF source)
OLD = '''    else
    {
        int j;
        NvU8 first = va[0x3431];
        for (j = 0; j < 30000; j++)
        {
            if (va[0x3431] != first)
            {
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS verbyte %02x->%02x at %d ms\\n",
                          first, va[0x3431], j / 10);
                first = va[0x3431];
            }
            osDelayUs(100);
        }
    }
'''
if s.count(OLD) != 1:
    print("watch anchor", s.count(OLD)); sys.exit(1)
s = s.replace(OLD, "", 1)

open(P, "w").write(s)
print("patched multi-launch probe")
