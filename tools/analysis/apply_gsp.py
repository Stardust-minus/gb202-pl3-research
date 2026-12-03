p="src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s=open(p).read()
assert "BF16 research oracle" not in s
anchor="/*!\n * @brief Creates and populates the GSP-FMC/ACR arguments for booting GSP-RM.\n */\n"
assert s.count(anchor)==1
defs=anchor+"/* BF16 research oracle */\n#ifndef BF16_WPR_VARY\n#define BF16_WPR_VARY 0\n#endif\n#ifndef BF16_WPR_VALUE\n#define BF16_WPR_VALUE 0ULL\n#endif\n"
s=s.replace(anchor,defs,1)
a2="    pGspFmcBootParams->gspRmParams.target = _kgspMemdescToDmaTarget(pKernelGsp->pLibosInitArgumentsDescriptor);\n"
assert s.count(a2)==1
ov="\n#if BF16_WPR_VARY != 0\n    {\n    GspFwWprMeta *wm = pKernelGsp->pWprMeta;\n    if (wm != NULL) {\n        switch (BF16_WPR_VARY) {\n"
fields=["magic","revision","verified","fbSize","frtsSize","gspFwHeapSize","nonWprHeapSize","sizeOfBootloader","sysmemAddrOfBootloader","bootloaderCodeOffset","bootloaderDataOffset","bootloaderManifestOffset","sysmemAddrOfSignature","sizeOfSignature","sysmemAddrOfRadix3Elf","sizeOfRadix3Elf"]
for i,f in enumerate(fields,1):
    ov+="        case %d: wm->%s = BF16_WPR_VALUE; break;\n"%(i,f)
ov+="        case 17: wm->sysmemAddrOfSignature += BF16_WPR_VALUE; break;\n"
ov+="        case 18: wm->sysmemAddrOfRadix3Elf += BF16_WPR_VALUE; break;\n"
ov+="        case 19: pGspFmcBootParams->bootGspRmParams.target = (GSP_DMA_TARGET)BF16_WPR_VALUE; break;\n"
ov+="        case 20: pGspFmcBootParams->bootGspRmParams.gspRmDescSize = (NvU32)BF16_WPR_VALUE; break;\n"
ov+="        case 21: pGspFmcBootParams->bootGspRmParams.wprCarveoutOffset = BF16_WPR_VALUE; break;\n"
ov+="        case 22: pGspFmcBootParams->bootGspRmParams.wprCarveoutSize = (NvU32)BF16_WPR_VALUE; break;\n"
ov+="        case 23: pGspFmcBootParams->bootGspRmParams.bIsGspRmBoot = (NvBool)BF16_WPR_VALUE; break;\n"
ov+="        case 24: pGspFmcBootParams->bootGspRmParams.bInstInSysMode = (NvBool)BF16_WPR_VALUE; break;\n"
ov+="        case 25: pGspFmcBootParams->gspRmParams.target = (GSP_DMA_TARGET)BF16_WPR_VALUE; break;\n"
ov+="        case 26: pGspFmcBootParams->gspRmParams.bootArgsOffset = BF16_WPR_VALUE; break;\n"
ov+="        case 27: pGspFmcBootParams->initParams.regkeys = (NvU32)BF16_WPR_VALUE; break;\n"
ov+="        case 28: pGspFmcBootParams->gspRmMemParams.flushSysmemAddrValLo = (NvU32)BF16_WPR_VALUE; pGspFmcBootParams->gspRmMemParams.flushSysmemAddrValHi = (NvU32)(BF16_WPR_VALUE>>32); break;\n"
ov+="        default: break; }\n"
ov+="    }\n    NV_PRINTF(LEVEL_ERROR, \"BF16: WPR VARY %d=%#llx applied\n\", (int)BF16_WPR_VARY, (NvU64)BF16_WPR_VALUE);\n    }\n#endif\n"
ov+="    NV_PRINTF(LEVEL_ERROR, \"BF16: BOOTPARAMS regkeys=%x desc=%#llx sz=%x target=%u bBoot=%u bInstSys=%u args=%#llx argt=%u carve=%#llx/%x\n\",\n"
ov+="        pGspFmcBootParams->initParams.regkeys, pGspFmcBootParams->bootGspRmParams.gspRmDescOffset,\n"
ov+="        pGspFmcBootParams->bootGspRmParams.gspRmDescSize, pGspFmcBootParams->bootGspRmParams.target,\n"
ov+="        pGspFmcBootParams->bootGspRmParams.bIsGspRmBoot, pGspFmcBootParams->bootGspRmParams.bInstInSysMode,\n"
ov+="        pGspFmcBootParams->gspRmParams.bootArgsOffset, pGspFmcBootParams->gspRmParams.target,\n"
ov+="        pGspFmcBootParams->bootGspRmParams.wprCarveoutOffset, pGspFmcBootParams->bootGspRmParams.wprCarveoutSize);\n"
s=s.replace(a2,a2+ov,1)
open(p,"w").write(s); print("gsp ok")
