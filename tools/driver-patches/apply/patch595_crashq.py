path = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
src = open(path).read()

anchor = '''        default:
        {
            NV_PRINTF(LEVEL_ERROR,
                      "Fatal GSP-FMC Error: Unknown version (0x%x). Full error code: 0x%x\\n",
                      version, errorCode);
            break;
        }
    }
'''

block = r'''
    {
        KernelCrashCatEngine *pCrashCatEng = staticCast(pKernelGsp, KernelCrashCatEngine);
        MEMORY_DESCRIPTOR *pQ = kcrashcatEngineGetQueueMemDesc(pCrashCatEng);
        if (pQ != NULL)
        {
            NvU64 bf16Sz = memdescGetSize(pQ);
            NvU64 bf16MapSz = (bf16Sz < 0x40) ? bf16Sz : 0x40;
            NvP64 bf16Va = NvP64_NULL;
            NvP64 bf16Priv = NvP64_NULL;
            if ((bf16MapSz >= 0x20) &&
                (memdescMap(pQ, 0, bf16MapSz, NV_TRUE, NV_PROTECT_WRITEABLE,
                            &bf16Va, &bf16Priv) == NV_OK))
            {
                NvU32 *p = (NvU32 *)KERNEL_POINTER_FROM_NvP64(NvU8 *, bf16Va);
                NV_PRINTF(LEVEL_ERROR, "BF16: crashq sz=0x%llx %08x %08x %08x %08x %08x %08x %08x %08x\n",
                          (unsigned long long)bf16Sz, p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7]);
                memdescUnmap(pQ, NV_TRUE, bf16Va, bf16Priv);
            }
        }
    }
'''

if "BF16: crashq" not in src:
    if src.count(anchor) != 1:
        raise SystemExit(f"anchor count {src.count(anchor)}")
    src = src.replace(anchor, anchor + block, 1)

open(path, "w").write(src)
print("patched crashq")
