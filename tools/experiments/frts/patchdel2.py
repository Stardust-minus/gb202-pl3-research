import re
q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "BF16_RACE_US 5" in t and "BF16_RACE_ONCE" not in t:
    a="#ifndef BF16_RACE_US\n#define BF16_RACE_US 5\n#endif\n"
    assert t.count(a)==1
    t=t.replace(a,a+"#ifndef BF16_RACE_ONCE\n#define BF16_RACE_ONCE 0\n#endif\n#ifndef BF16_RACE_DELAY_US\n#define BF16_RACE_DELAY_US 1000\n#endif\n",1)
m=re.search(r"    if \(va != NULL\) \{\n(.|\n)*?    \}\n    NV_PRINTF\(LEVEL_ERROR, \"BF16: RACE done", t)
assert m, "body not found"
new="""    if (va != NULL) {
#if BF16_RACE_ONCE
        osDelayUs((NvU32)BF16_RACE_DELAY_US);
        va[BF16_RACE_OFF] ^= 1;
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once at %d us\\n", (int)BF16_RACE_DELAY_US);
#else
        for (i = 0; i < 80000; i++) { va[BF16_RACE_OFF] ^= 1; osDelayUs((NvU32)BF16_RACE_US); }
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
#endif
    }
    NV_PRINTF(LEVEL_ERROR, "BF16: RACE done"""
t=t[:m.start()]+new+t[m.end():]
open(q,"w").write(t); print("del2 ok")
