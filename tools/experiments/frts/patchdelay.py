import re
q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "BF16_RACE_DELAY_US" not in t:
    a="#ifndef BF16_RACE_ONCE\n#define BF16_RACE_ONCE 0\n#endif\n"
    assert t.count(a)==1
    t=t.replace(a,a+"#ifndef BF16_RACE_DELAY_US\n#define BF16_RACE_DELAY_US 1000\n#endif\n",1)
m=re.search(r"#if BF16_RACE_ONCE\n(.|\n)*?#else\n", t)
assert m, "block not found"
new="#if BF16_RACE_ONCE\n        osDelayUs((NvU32)BF16_RACE_DELAY_US);\n        va[BF16_RACE_OFF] ^= 1;\n        NV_PRINTF(LEVEL_ERROR, \"BF16: RACE once flipped after %d us\\n\", (int)BF16_RACE_DELAY_US);\n#else\n"
t=t[:m.start()]+new+t[m.end():]
open(q,"w").write(t); print("delay ok")
