F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("#define BF16_RACE_SWEEP_STEP 0x100\n",
    "#define BF16_RACE_SWEEP_STEP 0x100\n#endif\n#ifndef BF16_RACE_DELAY2_US\n#define BF16_RACE_DELAY2_US 0\n")

rep("""#elif BF16_RACE_SWEEP
        { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
              va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }""",
"""#elif BF16_RACE_SWEEP
        { int k; for (k = 0; k < BF16_RACE_SWEEP_N; k++)
              va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1; }
        if (BF16_RACE_DELAY2_US > BF16_RACE_DELAY_US) {
            osDelayUs((NvU32)(BF16_RACE_DELAY2_US - BF16_RACE_DELAY_US));
            for (k = 0; k < BF16_RACE_SWEEP_N; k++)
                va[bf16_race_off + (NvU32)k * BF16_RACE_SWEEP_STEP] ^= 1;
            NV_PRINTF(LEVEL_ERROR, "BF16: RACE double at %d us\\n", (int)BF16_RACE_DELAY2_US);
        }""")

open(F,'w').write(t)
print("ok")
