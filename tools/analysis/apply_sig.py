p="src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c"
s=open(p).read()
a="static NV_STATUS\n_kgspCreateSignatureMemdesc\n"
assert s.count(a)==1
defs=a+"/* BF16 research: signature-section tamper */\n#ifndef BF16_SIG_TAMPER\n#define BF16_SIG_TAMPER 0\n#endif\n#ifndef BF16_SIG_OFF\n#define BF16_SIG_OFF 0x0\n#endif\n#ifndef BF16_SIG_XOR\n#define BF16_SIG_XOR 0x01\n#endif\n#ifndef BF16_SIG_VALUE\n#define BF16_SIG_VALUE 0ULL\n#endif\n#ifndef BF16_SIG_WIDTH\n#define BF16_SIG_WIDTH 1\n#endif\n"
s=s.replace(a,defs,1)
c="    portMemCopy(pSignatureVa, memdescGetSize(pKernelGsp->pSignatureMemdesc),\n        pGspFw->pSignatureData, pGspFw->signatureSize);\n"
assert s.count(c)==1
blk=c+"\n#if BF16_SIG_TAMPER != 0\n    if (pSignatureVa != NULL && memdescGetSize(pKernelGsp->pSignatureMemdesc) > (NvU64)(BF16_SIG_OFF + BF16_SIG_WIDTH)) {\n        NvU64 old = 0; NvU32 i;\n        for (i = 0; i < (NvU32)BF16_SIG_WIDTH; i++) old |= ((NvU64)pSignatureVa[BF16_SIG_OFF + i]) << (8*i);\n        if (BF16_SIG_TAMPER == 1) { for (i = 0; i < (NvU32)BF16_SIG_WIDTH; i++) pSignatureVa[BF16_SIG_OFF + i] ^= (NvU8)BF16_SIG_XOR; }\n        else { for (i = 0; i < (NvU32)BF16_SIG_WIDTH; i++) pSignatureVa[BF16_SIG_OFF + i] = (NvU8)(BF16_SIG_VALUE >> (8*i)); }\n        NV_PRINTF(LEVEL_ERROR, \"BF16: SIG off=%#x w=%u old=%#llx new=%#llx\n\", (unsigned)BF16_SIG_OFF, (unsigned)BF16_SIG_WIDTH, old, (NvU64)BF16_SIG_VALUE);\n    }\n#endif\n"
s=s.replace(c,blk,1)
open(p,"w").write(s); print("sig ok")
