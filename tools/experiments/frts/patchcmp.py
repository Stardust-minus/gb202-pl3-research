F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("static volatile int bf16_race_flip_done;",
    "static volatile int bf16_race_flip_done;\nstatic MEMORY_DESCRIPTOR *bf16_race_d;")

rep("""        va = memdescMapInternal(a->pGpu, d, TRANSFER_FLAGS_NONE);
        if (va != NULL) {""",
"""        bf16_race_d = d;
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE d=%p field=%p\\n", d, a->pKernelGsp->pGspUCodeRadix3Descriptor);
        va = memdescMapInternal(a->pGpu, d, TRANSFER_FLAGS_NONE);
        if (va != NULL) {""")

rep("""#if BF16_RACE && BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        bf16_race_flip_pre_cot(pGpu, pKernelGsp);
#endif""",
"""#if BF16_RACE && BF16_RACE_ANCHOR == 5
        NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT d=%p field=%p raceD=%p\\n",
                  bf16_race_d, pKernelGsp->pGspUCodeRadix3Descriptor, bf16_race_d);
#if BF16_RACE_PRECOT
        bf16_race_flip_pre_cot(pGpu, pKernelGsp);
#endif
#endif""")

open(F,'w').write(t)
print("ok")
