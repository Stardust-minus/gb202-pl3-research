F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("static volatile int bf16_race_flip_done;\nstatic MEMORY_DESCRIPTOR *bf16_race_d;",
    "static volatile int bf16_race_flip_done;\nstatic MEMORY_DESCRIPTOR *bf16_race_d;\nstatic void bf16_race_flip_pre_cot(OBJGPU *pGpu, KernelGsp *pKernelGsp);")

rep("""        bf16_race_arg.pGpu = pGpu;
        bf16_race_arg.pKernelGsp = pKernelGsp;
        bf16_race_thr = bf16_krun(bf16_race_fn, &bf16_race_arg);""",
"""        bf16_race_arg.pGpu = pGpu;
        bf16_race_arg.pKernelGsp = pKernelGsp;
#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        bf16_race_flip_pre_cot(pGpu, pKernelGsp);
#endif
        bf16_race_thr = bf16_krun(bf16_race_fn, &bf16_race_arg);""")

open(F,'w').write(t)
print("ok")
