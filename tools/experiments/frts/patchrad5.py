F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()

def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("struct bf16_race_arg { OBJGPU *pGpu; KernelGsp *pKernelGsp; };",
    "struct bf16_race_arg { OBJGPU *pGpu; KernelGsp *pKernelGsp; NvU64 imgSize; };")

rep("""    NV_PRINTF(LEVEL_ERROR, "BF16: RACE entered\\n");
    if (bf16_race_va != NULL) { va = bf16_race_va; }
    else { va = memdescMapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, TRANSFER_FLAGS_NONE); }
""",
"""    NV_PRINTF(LEVEL_ERROR, "BF16: RACE entered\\n");
#if BF16_RACE_ANCHOR == 5
    {
        MEMORY_DESCRIPTOR *d = NULL;
        int w;
        for (w = 0; w < 4000 && d == NULL; w++) {
            d = a->pKernelGsp->pGspUCodeRadix3Descriptor;
            if (d == NULL) osDelayUs(1000);
        }
        if (d == NULL) { NV_PRINTF(LEVEL_ERROR, "BF16: RACE no radix3\\n"); return 0; }
        va = memdescMapInternal(a->pGpu, d, TRANSFER_FLAGS_NONE);
        if (va != NULL) {
            bf16_race_off = (NvU32)(memdescGetSize(d) - a->imgSize) + BF16_RACE_CDELTA;
            osDelayUs(200000);
        }
    }
#else
    if (bf16_race_va != NULL) { va = bf16_race_va; }
    else { va = memdescMapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, TRANSFER_FLAGS_NONE); }
#endif
""")

rep("        if (bf16_race_va == NULL) memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);",
"""#if BF16_RACE_ANCHOR == 5
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspUCodeRadix3Descriptor, 0);
#else
        if (bf16_race_va == NULL) memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
#endif
""")

rep("#if BF16_RACE_ANCHOR == 4",
"""#if BF16_RACE_ANCHOR == 5
        bf16_race_off = 0;
        bf16_race_arg.imgSize = pGspFw->imageSize;
#elif BF16_RACE_ANCHOR == 4
""")

open(F,'w').write(t)
print("ok")
