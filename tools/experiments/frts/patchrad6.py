F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
a="""        osDelayUs((NvU32)BF16_RACE_DELAY_US);
        va[bf16_race_off] ^= 1;"""
b="""        osDelayUs((NvU32)BF16_RACE_DELAY_US);
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE pre %02x %02x %02x %02x\\n",
                  va[bf16_race_off], va[bf16_race_off+1], va[bf16_race_off+2], va[bf16_race_off+3]);
        va[bf16_race_off] ^= 1;
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);"""
assert t.count(a)==1
open(F,'w').write(t.replace(a,b))
print("ok")
