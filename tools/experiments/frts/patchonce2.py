q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
old="""#if BF16_RACE_ONCE
        va[BF16_RACE_OFF] ^= 1;
        osDelayUs(600000);
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once done\\n");
#else
        for (i = 0; i < 80000; i++) { va[BF16_RACE_OFF] ^= 1; osDelayUs((NvU32)BF16_RACE_US); }
#endif
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);"""
new="""#if BF16_RACE_ONCE
        va[BF16_RACE_OFF] ^= 1;
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once flipped\\n");
#else
        for (i = 0; i < 80000; i++) { va[BF16_RACE_OFF] ^= 1; osDelayUs((NvU32)BF16_RACE_US); }
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
#endif"""
assert t.count(old)==1
open(q,"w").write(t.replace(old,new,1)); print("once2")
