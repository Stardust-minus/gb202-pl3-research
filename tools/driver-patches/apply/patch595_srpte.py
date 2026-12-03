import sys
path = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/turing/kernel_gsp_tu102.c"
src = open(path).read()

helper = r'''
static void
_bf16SrPteSwap
(
    OBJGPU    *pGpu,
    KernelGsp *pKernelGsp,
    NvU64      dataSize
)
{
    NvU32 swap = 0;
    NvU64 n3, n2, n1, off2, size;
    NvP64 pVa = NvP64_NULL;
    NvP64 pPriv = NvP64_NULL;
    NvU8 *pBuf;
    extern NV_STATUS osReadRegistryDword(OBJGPU *, const char *, NvU32 *);

    if ((osReadRegistryDword(pGpu, "BF16SrPteSwap", &swap) != NV_OK) || (swap == 0))
        return;
    if (pKernelGsp->pSRRadix3Descriptor == NULL || dataSize == 0)
        return;

    n3 = (dataSize + 4095) >> 12;
    n2 = ((n3 - 1) >> 9) + 1;
    n1 = ((n2 - 1) >> 9) + 1;
    off2 = (1 + n1) << 12;
    size = memdescGetSize(pKernelGsp->pSRRadix3Descriptor);

    if (memdescMap(pKernelGsp->pSRRadix3Descriptor, 0, size, NV_TRUE,
                   NV_PROTECT_WRITEABLE, &pVa, &pPriv) != NV_OK)
    {
        NV_PRINTF(LEVEL_ERROR, "BF16SR: PTE map failed\n");
        return;
    }

    pBuf = KERNEL_POINTER_FROM_NvP64(NvU8 *, pVa);
    {
        NvU64 *pPte = (NvU64 *)(pBuf + off2);
        NvU64 tmp = pPte[0];
        pPte[0] = pPte[1];
        pPte[1] = tmp;
        NV_PRINTF(LEVEL_ERROR, "BF16SR: PTE swap 0<->1 p0=0x%llx p1=0x%llx\n",
                  (unsigned long long)pPte[0], (unsigned long long)pPte[1]);
    }

    memdescUnmap(pKernelGsp->pSRRadix3Descriptor, NV_TRUE, pVa, pPriv);
}
'''

anchor1 = "NV_STATUS\nkgspPrepareSuspendResumeData_TU102"
if "_bf16SrPteSwap" not in src:
    if src.count(anchor1) != 1:
        print("anchor1 count", src.count(anchor1))
        sys.exit(1)
    src = src.replace(anchor1, helper + "\n" + anchor1, 1)

anchor2 = "    gspfwSRMeta.sysmemAddrOfSuspendResumeData = memdescGetPhysAddr"
call = "    _bf16SrPteSwap(pGpu, pKernelGsp, gspfwSRMeta.sizeOfSuspendResumeData);\n\n"
if call not in src:
    if src.count(anchor2) != 1:
        print("anchor2 count", src.count(anchor2))
        sys.exit(1)
    src = src.replace(anchor2, call + anchor2, 1)

open(path, "w").write(src)
print("patched")
