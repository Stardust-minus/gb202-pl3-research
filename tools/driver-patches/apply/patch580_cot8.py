path = "/root/src580/src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c"
src = open(path).read()

if "BF16_COT_VARY 8" not in src:
    src = src.replace("#define BF16_COT_VARY 2", "#define BF16_COT_VARY 8", 1)
if "BF16_COT_VALUE 0x200000ULL" not in src:
    src = src.replace("#define BF16_COT_VALUE 0x40000000ULL", "#define BF16_COT_VALUE 0x200000ULL", 1)

anchor = "    case 7: pKernelFsp->pCotPayload->size = (NvU16)BF16_COT_VALUE; break;"
add = "\n    case 8: pKernelFsp->pCotPayload->frtsSysmemSize = (NvU32)BF16_COT_VALUE; break;"
if "case 8:" not in src:
    if src.count(anchor) != 1:
        raise SystemExit(f"anchor count {src.count(anchor)}")
    src = src.replace(anchor, anchor + add, 1)

open(path, "w").write(src)
print("patched cot8")
