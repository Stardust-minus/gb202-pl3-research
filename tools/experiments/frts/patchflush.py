F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b,n=1):
    global t
    assert t.count(a)==n, (a[:60], t.count(a))
    t=t.replace(a,b)

rep("""#ifndef BF16_RACE_DELAY2_US
#define BF16_RACE_DELAY2_US 0
#endif
""",
"""#ifndef BF16_RACE_DELAY2_US
#define BF16_RACE_DELAY2_US 0
#endif
#define BF16_FLIP(v, o) do { \\
    int k_; \\
    for (k_ = 0; k_ < (BF16_RACE_SWEEP ? BF16_RACE_SWEEP_N : 1); k_++) { \\
        NvU32 i_ = (o) + (NvU32)k_ * (BF16_RACE_SWEEP ? BF16_RACE_SWEEP_STEP : 1); \\
        v[i_] ^= 1; \\
        __asm__ __volatile__("clflush %0" :: "m"(v[i_])); \\
    } \\
    __asm__ __volatile__("mfence" ::: "memory"); \\
} while (0)
""")

# helper sweep
rep("""#if BF16_RACE_SWEEP
    { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
          va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
#else
    va[bf16_race_off] ^= 1;
#endif""",
"""    BF16_FLIP(va, bf16_race_off);""")

# precot revert
rep("""#if BF16_RACE_SWEEP
            { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
                  va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
#else
            va[bf16_race_off] ^= 1;
#endif""",
"""            BF16_FLIP(va, bf16_race_off);""")

# sweep branch
rep("""#elif BF16_RACE_SWEEP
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
#endif""",
"""#else
        BF16_FLIP(va, bf16_race_off);
        if (BF16_RACE_DELAY2_US > BF16_RACE_DELAY_US) {
            osDelayUs((NvU32)(BF16_RACE_DELAY2_US - BF16_RACE_DELAY_US));
            BF16_FLIP(va, bf16_race_off);
            NV_PRINTF(LEVEL_ERROR, "BF16: RACE double at %d us\\n", (int)BF16_RACE_DELAY2_US);
        }
#endif""")

open(F,'w').write(t)
print("ok")
