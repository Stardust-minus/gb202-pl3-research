q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "BF16_SCRATCH" not in t:
    a="#ifndef BF16_RACE\n#define BF16_RACE 1\n#endif\n"
    assert t.count(a)==1
    t=t.replace(a,a+"#ifndef BF16_SCRATCH\n#define BF16_SCRATCH 1\n#endif\n",1)
    anchor="NV_STATUS\nkgspPopulateWprMeta_GH100\n"
    assert t.count(anchor)==1
    code="""#if BF16_SCRATCH
static struct task_struct *bf16_sc_thr;
static int bf16_sc_started;
static int bf16_sc_fn(void *data)
{
    OBJGPU *pGpu = (OBJGPU *)data;
    NvU32 last[4] = { ~0U, ~0U, ~0U, ~0U };
    int i, j;
    NV_PRINTF(LEVEL_ERROR, "BF16: SCR start\\n");
    for (i = 0; i < 400; i++) {
        for (j = 0; j < 4; j++) {
            NvU32 v = GPU_REG_RD32(pGpu, NV_PFSP_FALCON_COMMON_SCRATCH_GROUP_2(j));
            if (v != last[j]) { NV_PRINTF(LEVEL_ERROR, "BF16: SCR %d=%x ms=%d\\n", j, v, i); last[j] = v; }
        }
        osDelayUs(1000);
    }
    NV_PRINTF(LEVEL_ERROR, "BF16: SCR done\\n");
    return 0;
}
#endif

"""
    t=t.replace(anchor, code+anchor,1)
    b="""    pWprMeta->sizeOfBootloader = pKernelGsp->gspRmBootUcodeSize;"""
    assert t.count(b)==1
    t=t.replace(b,"""#if BF16_SCRATCH
    if (!bf16_sc_started) { bf16_sc_started = 1; bf16_sc_thr = bf16_krun(bf16_sc_fn, (void *)pGpu); }
#endif
"""+b,1)
open(q,"w").write(t); print("sc ok")
