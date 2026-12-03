F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("#define BF16_RACE_DELAY_US 0\n",
    "#define BF16_RACE_DELAY_US 0\n#endif\n#ifndef BF16_RACE_PRECOT\n#define BF16_RACE_PRECOT 1\n")

rep("""#if BF16_RACE_ANCHOR == 5
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#else
        va[bf16_race_off] ^= 1;
#endif""",
"""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#else
        va[bf16_race_off] ^= 1;
#endif""")

rep("#if BF16_RACE && BF16_RACE_ANCHOR == 5\nstatic void bf16_race_flip_pre_cot",
    "#if BF16_RACE && BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT\nstatic void bf16_race_flip_pre_cot")

rep("#if BF16_RACE && BF16_RACE_ANCHOR == 5\n        bf16_race_flip_pre_cot(pGpu, pKernelGsp);",
    "#if BF16_RACE && BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT\n        bf16_race_flip_pre_cot(pGpu, pKernelGsp);")

open(F,'w').write(t)
print("ok")
