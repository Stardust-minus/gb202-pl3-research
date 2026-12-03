q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
a="#ifndef BF16_RACE_US\n#define BF16_RACE_US 5\n#endif\n"
assert t.count(a)==1
t=t.replace(a,a+"#ifndef BF16_RACE_ONCE\n#define BF16_RACE_ONCE 0\n#endif\n",1)
old="""    if (va != NULL) {
        for (i = 0; i < 80000; i++) { va[BF16_RACE_OFF] ^= 1; osDelayUs((NvU32)BF16_RACE_US); }
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
    }"""
new="""    if (va != NULL) {
#if BF16_RACE_ONCE
        va[BF16_RACE_OFF] ^= 1;
        osDelayUs(600000);
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once done\\n");
#else
        for (i = 0; i < 80000; i++) { va[BF16_RACE_OFF] ^= 1; osDelayUs((NvU32)BF16_RACE_US); }
#endif
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
    }"""
assert t.count(old)==1
open(q,"w").write(t.replace(old,new,1)); print("once")
