import re
p="/root/src580/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c"
s=open(p).read()
a="#ifndef BF16_SIG_MODE\n#define BF16_SIG_MODE 0\n#endif\n"
assert s.count(a)==1
s=s.replace(a, a+"\n#ifndef BF16_SIGBUF\n#define BF16_SIGBUF 0\n#endif\nNvU64 bf16SigSecOff = 0;\n", 1)
old="""    NV_CHECK_OK_OR_RETURN(LEVEL_ERROR,
        memdescCreate(&pKernelGsp->pSignatureMemdesc, pGpu,
            NV_ALIGN_UP(pGspFw->signatureSize, 256), 256,
            NV_TRUE, ADDR_SYSMEM, NV_MEMORY_CACHED, flags));"""
new="""    NvU64 bf16BufSize = NV_ALIGN_UP(pGspFw->signatureSize, 256);
#if BF16_SIGBUF == 1
    bf16BufSize += 0x2000; bf16SigSecOff = 0x1000;
#elif BF16_SIGBUF == 2
    bf16BufSize += 0x1000; bf16SigSecOff = bf16BufSize - pGspFw->signatureSize;
#else
    bf16SigSecOff = 0;
#endif
    NV_CHECK_OK_OR_RETURN(LEVEL_ERROR,
        memdescCreate(&pKernelGsp->pSignatureMemdesc, pGpu,
            bf16BufSize, 256,
            NV_TRUE, ADDR_SYSMEM, NV_MEMORY_CACHED, flags));"""
assert old in s; s=s.replace(old,new,1)
old2="""    portMemCopy(pSignatureVa, memdescGetSize(pKernelGsp->pSignatureMemdesc),
        pGspFw->pSignatureData, pGspFw->signatureSize);"""
new2="""#if BF16_SIGBUF != 0
    portMemSet(pSignatureVa, 0, bf16BufSize);
#endif
    portMemCopy(pSignatureVa + bf16SigSecOff, pGspFw->signatureSize,
        pGspFw->pSignatureData, pGspFw->signatureSize);
    NvU8 *pSig = pSignatureVa + bf16SigSecOff;"""
assert old2 in s; s=s.replace(old2,new2,1)
s=s.replace("memdescGetSize(pKernelGsp->pSignatureMemdesc) > (NvU64)(BF16_SIG_OFF + BF16_SIG_WIDTH)",
            "memdescGetSize(pKernelGsp->pSignatureMemdesc) > (NvU64)(bf16SigSecOff + BF16_SIG_OFF + BF16_SIG_WIDTH)")
s=s.replace("pSignatureVa[BF16_SIG_OFF", "pSig[BF16_SIG_OFF")
s=s.replace("portMemCopy(pSignatureVa + 0x", "portMemCopy(pSig + 0x")
s=s.replace("portMemCopy(pSignatureVa, 0x1000, bf16_sec", "portMemCopy(pSig, 0x1000, bf16_sec")
s=s.replace("*(NvU32*)(pSignatureVa+__o", "*(NvU32*)(pSig+__o")
s=s.replace("(NvU32 *)(pSignatureVa + 0x87c)", "(NvU32 *)(pSig + 0x87c)")
open(p,"w").write(s)
q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
o="    if (pKernelGsp->pSignatureMemdesc != NULL)\n    {\n        pWprMeta->sysmemAddrOfSignature = memdescGetPhysAddr(pKernelGsp->pSignatureMemdesc, AT_GPU, 0);"
n="    extern NvU64 bf16SigSecOff;\n" + o.replace("memdescGetPhysAddr(pKernelGsp->pSignatureMemdesc, AT_GPU, 0);",
    "memdescGetPhysAddr(pKernelGsp->pSignatureMemdesc, AT_GPU, 0) + bf16SigSecOff;")
assert o in t; t=t.replace(o,n,1)
open(q,"w").write(t)
print("patched")
