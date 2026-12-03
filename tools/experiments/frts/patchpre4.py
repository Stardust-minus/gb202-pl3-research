F='/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
t=open(F).read()
a="""static void bf16_race_flip_pre_cot(OBJGPU *pGpu, KernelGsp *pKernelGsp)
{
    MEMORY_DESCRIPTOR *d = pKernelGsp->pGspUCodeRadix3Descriptor;
    NvU8 *va;
    if (bf16_race_flip_done || d == NULL) return;
    va = memdescMapInternal(pGpu, d, TRANSFER_FLAGS_NONE);
    if (va == NULL) { NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT map fail\\n"); return; }
    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT pre %02x @0x%x n=%d st=0x%x\\n",
              va[bf16_race_off], bf16_race_off, BF16_RACE_SWEEP_N, BF16_RACE_SWEEP_STEP);"""
b="""static void bf16_race_flip_pre_cot(OBJGPU *pGpu, KernelGsp *pKernelGsp)
{
    MEMORY_DESCRIPTOR *d = pKernelGsp->pGspUCodeRadix3Descriptor;
    NvU8 *va;
    NvU32 off;
    if (bf16_race_flip_done || d == NULL || bf16_race_arg.imgSize == 0) return;
    va = memdescMapInternal(pGpu, d, TRANSFER_FLAGS_NONE);
    if (va == NULL) { NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT map fail\\n"); return; }
    off = (NvU32)(memdescGetSize(d) - bf16_race_arg.imgSize) + BF16_RACE_CDELTA;
    bf16_race_off = off;
    NV_PRINTF(LEVEL_ERROR, "BF16: PRE-COT pre %02x @0x%x n=%d st=0x%x\\n",
              va[off], off, BF16_RACE_SWEEP_N, BF16_RACE_SWEEP_STEP);"""
assert t.count(a)==1
open(F,'w').write(t.replace(a,b))
print("ok")
