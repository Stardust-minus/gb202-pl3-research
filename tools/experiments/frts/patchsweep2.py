F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("#ifndef BF16_RACE_PRECOT\n#define BF16_RACE_PRECOT 0\n#endif\n",
"""#ifndef BF16_RACE_PRECOT
#define BF16_RACE_PRECOT 0
#endif
#ifndef BF16_RACE_SWEEP
#define BF16_RACE_SWEEP 0
#endif
#ifndef BF16_RACE_SWEEP_N
#define BF16_RACE_SWEEP_N 64
#endif
#ifndef BF16_RACE_SWEEP_STEP
#define BF16_RACE_SWEEP_STEP 0x100
#endif
#ifndef BF16_RACE_DELAY2_US
#define BF16_RACE_DELAY2_US 0
#endif
""")

rep("""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#else
        va[bf16_race_off] ^= 1;
#endif
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once at %d us off=0x%x\\n", (int)BF16_RACE_DELAY_US, bf16_race_off);""",
"""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#elif BF16_RACE_SWEEP
        { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
              va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
        if (BF16_RACE_DELAY2_US > BF16_RACE_DELAY_US) {
            osDelayUs((NvU32)(BF16_RACE_DELAY2_US - BF16_RACE_DELAY_US));
            { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
                  va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
            NV_PRINTF(LEVEL_ERROR, "BF16: RACE double at %d us\\n", (int)BF16_RACE_DELAY2_US);
        }
#else
        va[bf16_race_off] ^= 1;
#endif
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once at %d us off=0x%x\\n", (int)BF16_RACE_DELAY_US, bf16_race_off);
#if BF16_RACE_ANCHOR == 5
        memdescUnmapInternal(a->pGpu, a->pKernelGsp->pGspUCodeRadix3Descriptor, 0);
#endif""")

open(F,'w').write(t)
print("ok")
