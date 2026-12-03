q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "BF16_RACE_ANCHOR" not in t:
    a="#ifndef BF16_RACE_CDELTA\n#define BF16_RACE_CDELTA 0\n#endif\n"
    assert t.count(a)==1, "cdelta anchor"
    t=t.replace(a,a+"#ifndef BF16_RACE_ANCHOR\n#define BF16_RACE_ANCHOR 0\n#endif\n",1)
    old="""        bf16_race_off = (NvU32)pRiscvDesc->monitorCodeOffset + BF16_RACE_CDELTA;"""
    assert t.count(old)==1, "off calc"
    new="""#if BF16_RACE_ANCHOR == 1
        bf16_race_off = (NvU32)pKernelGsp->gspRmBootUcodeSize + BF16_RACE_CDELTA;
#else
        bf16_race_off = (NvU32)pRiscvDesc->monitorCodeOffset + BF16_RACE_CDELTA;
#endif"""
    t=t.replace(old,new,1)
open(q,"w").write(t); print("tail ok")
