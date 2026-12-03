F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("#define BF16_RACE_PRECOT 1\n",
"""#define BF16_RACE_PRECOT 1
#endif
#ifndef BF16_RACE_SWEEP
#define BF16_RACE_SWEEP 0
#endif
#ifndef BF16_RACE_SWEEP_N
#define BF16_RACE_SWEEP_N 64
#endif
#ifndef BF16_RACE_SWEEP_STEP
#define BF16_RACE_SWEEP_STEP 0x400
""")

rep("""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#else
        va[bf16_race_off] ^= 1;
#endif
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);""",
"""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#elif BF16_RACE_SWEEP
        { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
              va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
#else
        va[bf16_race_off] ^= 1;
#endif
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);
#if BF16_RACE_ANCHOR == 5
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspUCodeRadix3Descriptor, 0);
#endif""")

open(F,'w').write(t)
print("ok")
