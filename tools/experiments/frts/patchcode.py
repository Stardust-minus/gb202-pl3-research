q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "bf16_race_off" not in t:
    a="#ifndef BF16_RACE_US\n#define BF16_RACE_US 5\n#endif\n"
    assert t.count(a)==1
    t=t.replace(a,a+"#ifndef BF16_RACE_CDELTA\n#define BF16_RACE_CDELTA 0\n#endif\n",1)
    a2="static struct bf16_race_arg bf16_race_arg;\n"
    assert t.count(a2)==1
    t=t.replace(a2,a2+"static NvU32 bf16_race_off = BF16_RACE_OFF;\n",1)
    t=t.replace("va[BF16_RACE_OFF] ^= 1;","va[bf16_race_off] ^= 1;")
    t=t.replace("NV_PRINTF(LEVEL_ERROR, \"BF16: RACE start va=%p off=0x%x us=%d\\n\", va, BF16_RACE_OFF, BF16_RACE_US);",
                "NV_PRINTF(LEVEL_ERROR, \"BF16: RACE start va=%p off=0x%x us=%d\\n\", va, bf16_race_off, BF16_RACE_US);",1)
    t=t.replace("NV_PRINTF(LEVEL_ERROR, \"BF16: RACE once at %d us\\n\", (int)BF16_RACE_DELAY_US);",
                "NV_PRINTF(LEVEL_ERROR, \"BF16: RACE once at %d us off=0x%x\\n\", (int)BF16_RACE_DELAY_US, bf16_race_off);",1)
    b="""        bf16_race_arg.pGpu = pGpu;"""
    assert t.count(b)==1
    t=t.replace(b,"""        bf16_race_off = (NvU32)pRiscvDesc->monitorCodeOffset + BF16_RACE_CDELTA;
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE desc codeOff=0x%x manifest=0x%x off=0x%x\\n", pRiscvDesc->monitorCodeOffset, pRiscvDesc->manifestOffset, bf16_race_off);
        bf16_race_arg.pGpu = pGpu;""",1)
open(q,"w").write(t); print("code ok")
