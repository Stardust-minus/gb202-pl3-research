import sys
path = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
src = open(path).read()

helper = r'''
static void
_bf16SrPteResume
(
    OBJGPU    *pGpu,
    KernelGsp *pKernelGsp
)
{
    NvU32 val = 0;
    GspFwSRMeta *pMeta;
    NvP64 pVa = NvP64_NULL;
    NvP64 pPriv = NvP64_NULL;
    NvU8 *pBuf;
    NvU64 dataSize, n3, n2, n1, off2, dataOff, size;
    extern NV_STATUS osReadRegistryDword(OBJGPU *, const char *, NvU32 *);

    if ((osReadRegistryDword(pGpu, "BF16SrPteResume", &val) != NV_OK) || (val == 0))
        return;
    if (pKernelGsp->pSRMetaDescriptor == NULL || pKernelGsp->pSRRadix3Descriptor == NULL)
        return;

    if (memdescMap(pKernelGsp->pSRMetaDescriptor, 0,
                   memdescGetSize(pKernelGsp->pSRMetaDescriptor), NV_TRUE,
                   NV_PROTECT_WRITEABLE, &pVa, &pPriv) != NV_OK)
        return;
    pMeta = KERNEL_POINTER_FROM_NvP64(GspFwSRMeta *, pVa);
    dataSize = pMeta->sizeOfSuspendResumeData;
    memdescUnmap(pKernelGsp->pSRMetaDescriptor, NV_TRUE, pVa, pPriv);

    if (dataSize == 0)
        return;

    n3 = (dataSize + 4095) >> 12;
    n2 = ((n3 - 1) >> 9) + 1;
    n1 = ((n2 - 1) >> 9) + 1;
    off2 = (1 + n1) << 12;
    dataOff = (1 + n1 + n2) << 12;
    size = memdescGetSize(pKernelGsp->pSRRadix3Descriptor);

    if (memdescMap(pKernelGsp->pSRRadix3Descriptor, 0, size, NV_TRUE,
                   NV_PROTECT_WRITEABLE, &pVa, &pPriv) != NV_OK)
        return;
    pBuf = KERNEL_POINTER_FROM_NvP64(NvU8 *, pVa);
    {
        NvU64 *pPte = (NvU64 *)(pBuf + off2);
        NvU64 pa0 = pPte[0], pa1 = pPte[1];
        NvU32 *q0 = (NvU32 *)(pBuf + dataOff);
        NvU32 *q1 = (NvU32 *)(pBuf + dataOff + 4096);
        NV_PRINTF(LEVEL_ERROR, "BF16SR: resume PTE p0=0x%llx p1=0x%llx d0=%08x/%08x d1=%08x/%08x\n",
                  (unsigned long long)pa0, (unsigned long long)pa1,
                  q0[0], q0[1], q1[0], q1[1]);
        if (val == 1)
        {
            pPte[0] = pa1;
            pPte[1] = pa0;
            NV_PRINTF(LEVEL_ERROR, "BF16SR: resume swapped 0<->1\n");
        }
    }
    memdescUnmap(pKernelGsp->pSRRadix3Descriptor, NV_TRUE, pVa, pPriv);
}
'''

anchor1 = "NV_STATUS\nkgspSetupGspFmcArgs_GH100"
if "_bf16SrPteResume" not in src:
    if src.count(anchor1) != 1:
        print("anchor1 count", src.count(anchor1))
        sys.exit(1)
    src = src.replace(anchor1, helper + "\n" + anchor1, 1)

anchor2 = "    if (bootMode == KGSP_BOOT_MODE_SR_RESUME)\n    {\n        pGspFmcBootParams->bootGspRmParams.gspRmDescOffset"
call = "    if (bootMode == KGSP_BOOT_MODE_SR_RESUME)\n    {\n        _bf16SrPteResume(pGpu, pKernelGsp);\n        pGspFmcBootParams->bootGspRmParams.gspRmDescOffset"
if call not in src:
    if src.count(anchor2) != 1:
        print("anchor2 count", src.count(anchor2))
        sys.exit(1)
    src = src.replace(anchor2, call, 1)

open(path, "w").write(src)
print("patched")
