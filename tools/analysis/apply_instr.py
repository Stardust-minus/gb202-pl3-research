import sys
def ins(path, anchor, text, before=True, count=1):
    s=open(path).read()
    assert s.count(anchor)==count, (path, anchor, s.count(anchor))
    s=s.replace(anchor, (text+anchor) if before else (anchor+text), 1)
    open(path,"w").write(s)

fsp="src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c"
DEFS=chr(10)+"/* BF16 research oracle */"+chr(10)
DEFS+="#ifndef BF16_COT_VARY"+chr(10)+"#define BF16_COT_VARY 0"+chr(10)+"#endif"+chr(10)
DEFS+="#ifndef BF16_COT_VALUE"+chr(10)+"#define BF16_COT_VALUE 0ULL"+chr(10)+"#endif"+chr(10)
ins(fsp, "// Blocks are 64 DWORDS"+chr(10)+"#define DWORDS_PER_EMEM_BLOCK 64U"+chr(10), DEFS, before=False)

OVR=chr(10)+"#if BF16_COT_VARY != 0"+chr(10)
OVR+="    switch (BF16_COT_VARY) {"+chr(10)
OVR+="    case 1: pKernelFsp->pCotPayload->frtsVidmemSize = (NvU32)BF16_COT_VALUE; break;"+chr(10)
OVR+="    case 2: pKernelFsp->pCotPayload->frtsVidmemOffset = (NvU64)BF16_COT_VALUE; break;"+chr(10)
OVR+="    case 3: pKernelFsp->pCotPayload->gspBootArgsSysmemOffset = (NvU64)BF16_COT_VALUE; break;"+chr(10)
OVR+="    case 4: pKernelFsp->pCotPayload->gspFmcSysmemOffset = (NvU64)BF16_COT_VALUE; break;"+chr(10)
OVR+="    case 5: pKernelFsp->pCotPayload->hash384[0] ^= (NvU32)BF16_COT_VALUE; break;"+chr(10)
OVR+="    case 6: pKernelFsp->pCotPayload->version = (NvU16)BF16_COT_VALUE; break;"+chr(10)
OVR+="    case 7: pKernelFsp->pCotPayload->size = (NvU16)BF16_COT_VALUE; break;"+chr(10)
OVR+="    default: break; }"+chr(10)
OVR+="    NV_PRINTF(LEVEL_ERROR, \"BF16: COT VARY %d=%#llx applied\n\", (int)BF16_COT_VARY, (NvU64)BF16_COT_VALUE);"+chr(10)
OVR+="#endif"+chr(10)
OVR+="    NV_PRINTF(LEVEL_ERROR, \"BF16: COT ver=%x size=%x fmc=%#llx frtsS{off=%#llx sz=%x} frtsV{off=%#llx sz=%x} args=%#llx\n\","+chr(10)
OVR+="        pKernelFsp->pCotPayload->version, pKernelFsp->pCotPayload->size,"+chr(10)
OVR+="        pKernelFsp->pCotPayload->gspFmcSysmemOffset, pKernelFsp->pCotPayload->frtsSysmemOffset,"+chr(10)
OVR+="        pKernelFsp->pCotPayload->frtsSysmemSize, pKernelFsp->pCotPayload->frtsVidmemOffset,"+chr(10)
OVR+="        pKernelFsp->pCotPayload->frtsVidmemSize, pKernelFsp->pCotPayload->gspBootArgsSysmemOffset);"+chr(10)
ins(fsp, "    status = kfspSendAndReadMessage(pGpu, pKernelFsp, (NvU8 *)pKernelFsp->pCotPayload,", OVR)

gsp="src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
GDEFS=chr(10)+"/* BF16 research oracle */"+chr(10)+"#ifndef BF16_WPR_VARY"+chr(10)+"#define BF16_WPR_VARY 0"+chr(10)+"#endif"+chr(10)
GDEFS+="#ifndef BF16_WPR_VALUE"+chr(10)+"#define BF16_WPR_VALUE 0ULL"+chr(10)+"#endif"+chr(10)
ins(gsp, "/*"+chr(10)+" * @brief Creates and populates the GSP-FMC/ACR arguments for booting GSP-RM."+chr(10)+" */"+chr(10), GDEFS, before=False)
print("step1 ok")
