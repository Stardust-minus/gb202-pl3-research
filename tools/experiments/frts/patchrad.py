q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "bf16_race_va" not in t:
    a="static NvU32 bf16_race_off = BF16_RACE_OFF;\n"
    assert t.count(a)==1
    t=t.replace(a,a+"static NvU8 *bf16_race_va = NULL;\nstatic NvU32 bf16_race_size = 0;\n",1)
    m="""    va = memdescMapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, TRANSFER_FLAGS_NONE);"""
    assert t.count(m)==1
    t=t.replace(m,"""    if (bf16_race_va != NULL) { va = bf16_race_va; }
    else { va = memdescMapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, TRANSFER_FLAGS_NONE); }""",1)
    u="""        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
#endif"""
    assert t.count(u)==1
    t=t.replace(u,"""        if (bf16_race_va == NULL) memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, 0);
#endif""",1)
    c="""#if BF16_RACE_ANCHOR == 1
        bf16_race_off = (NvU32)pKernelGsp->gspRmBootUcodeSize + BF16_RACE_CDELTA;"""
    assert t.count(c)==1
    t=t.replace(c,"""#if BF16_RACE_ANCHOR == 4
        bf16_race_va = (NvU8 *)pGspFw->pImageData;
        bf16_race_off = (NvU32)BF16_RACE_CDELTA;
        bf16_race_size = (NvU32)pGspFw->imageSize;
#elif BF16_RACE_ANCHOR == 1
        bf16_race_off = (NvU32)pKernelGsp->gspRmBootUcodeSize + BF16_RACE_CDELTA;""",1)
open(q,"w").write(t); print("rad ok")
