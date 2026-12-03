F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("""    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT pre %02x @0x%x\\n", va[bf16_race_off], bf16_race_off);
    va[bf16_race_off] ^= 1;
    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT post %02x\\n", va[bf16_race_off]);""",
"""    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT pre %02x @0x%x n=%d st=0x%x\\n",
              va[bf16_race_off], bf16_race_off, BF16_RACE_SWEEP_N, BF16_RACE_SWEEP_STEP);
#if BF16_RACE_SWEEP
    { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
          va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
#else
    va[bf16_race_off] ^= 1;
#endif
    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT post %02x\\n", va[bf16_race_off]);""")

rep("""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#elif BF16_RACE_SWEEP""",
"""#if BF16_RACE_ANCHOR == 5 && BF16_RACE_PRECOT
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
        if (BF16_RACE_DELAY2_US > BF16_RACE_DELAY_US) {
            osDelayUs((NvU32)(BF16_RACE_DELAY2_US - BF16_RACE_DELAY_US));
#if BF16_RACE_SWEEP
            { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
                  va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
#else
            va[bf16_race_off] ^= 1;
#endif
            NV_PRINTF(LEVEL_ERROR, "BF16: RACE revert at %d us\\n", (int)BF16_RACE_DELAY2_US);
        }
#elif BF16_RACE_SWEEP""")

open(F,'w').write(t)
print("ok")
