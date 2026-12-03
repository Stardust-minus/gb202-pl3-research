q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
old="""    struct bf16_race_arg *a = (struct bf16_race_arg *)data;
    NvU8 *va = memdescMapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, TRANSFER_FLAGS_NONE);
    int i;
    NV_PRINTF(LEVEL_ERROR, "BF16: RACE start va=%p off=0x%x us=%d\\n", va, BF16_RACE_OFF, BF16_RACE_US);"""
new="""    struct bf16_race_arg *a = (struct bf16_race_arg *)data;
    NvU8 *va;
    int i;
    NV_PRINTF(LEVEL_ERROR, "BF16: RACE entered\\n");
    va = memdescMapInternal(a->pGpu, a->pKernelGsp->pGspRmBootUcodeMemdesc, TRANSFER_FLAGS_NONE);
    NV_PRINTF(LEVEL_ERROR, "BF16: RACE start va=%p off=0x%x us=%d\\n", va, BF16_RACE_OFF, BF16_RACE_US);"""
assert t.count(old)==1
open(q,"w").write(t.replace(old,new,1)); print("race4")
