F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
def rep(a,b):
    global t
    assert t.count(a)==1, a[:70]
    t=t.replace(a,b)

rep("static NvU32 bf16_race_size = 0;",
    "static NvU32 bf16_race_size = 0;\nstatic volatile int bf16_race_flip_done;")

rep("""        NV_PRINTF(LEVEL_ERROR, "BF16: RACE pre %02x %02x %02x %02x\\n",
                  va[bf16_race_off], va[bf16_race_off+1], va[bf16_race_off+2], va[bf16_race_off+3]);
        va[bf16_race_off] ^= 1;
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);""",
"""        NV_PRINTF(LEVEL_ERROR, "BF16: RACE pre %02x %02x %02x %02x\\n",
                  va[bf16_race_off], va[bf16_race_off+1], va[bf16_race_off+2], va[bf16_race_off+3]);
#if BF16_RACE_ANCHOR == 5
        { int w; for (w = 0; w < 400000 && !bf16_race_flip_done; w++) { } }
#else
        va[bf16_race_off] ^= 1;
#endif
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE post %02x\\n", va[bf16_race_off]);""")

rep("""NV_STATUS
kgspBootstrap_GH100
(""",
"""#if BF16_RACE && BF16_RACE_ANCHOR == 5
static void bf16_race_flip_pre_cot(OBJGPU *pGpu, KernelGsp *pKernelGsp)
{
    MEMORY_DESCRIPTOR *d = pKernelGsp->pGspUCodeRadix3Descriptor;
    NvU8 *va;
    if (bf16_race_flip_done || d == NULL) return;
    va = memdescMapInternal(pGpu, d, TRANSFER_FLAGS_NONE);
    if (va == NULL) { NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT map fail\\n"); return; }
    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT pre %02x @0x%x\\n", va[bf16_race_off], bf16_race_off);
    va[bf16_race_off] ^= 1;
    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT post %02x\\n", va[bf16_race_off]);
    bf16_race_flip_done = 1;
    memdescUnmapInternal(pGpu, d, 0);
}
#endif

NV_STATUS
kgspBootstrap_GH100
(""")

rep("        NV_CHECK_OK_OR_RETURN(LEVEL_ERROR, kfspSendBootCommands_HAL(pGpu, pKernelFsp));",
"""#if BF16_RACE && BF16_RACE_ANCHOR == 5
        bf16_race_flip_pre_cot(pGpu, pKernelGsp);
#endif
        NV_CHECK_OK_OR_RETURN(LEVEL_ERROR, kfspSendBootCommands_HAL(pGpu, pKernelFsp));""")

open(F,'w').write(t)
print("ok")
