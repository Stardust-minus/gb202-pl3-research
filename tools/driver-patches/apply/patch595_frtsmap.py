#!/usr/bin/env python3
# Add FRTS buffer VA/PA and per-4KB map to the 595 boot-tail dump.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "BF16: FRTS blk" in s:
    print("already patched")
    sys.exit(0)

DECL_OLD = "                NvU32 bf16I, bf16Nz = 0;\n"
DECL_NEW = "                NvU32 bf16I, bf16Nz = 0;\n                NvU32 bf16Blk, bf16J, bf16Bnz;\n                NvU64 bf16Bh;\n"
if s.count(DECL_OLD) != 1:
    print("decl anchor", s.count(DECL_OLD))
    sys.exit(1)
s = s.replace(DECL_OLD, DECL_NEW, 1)

TAIL_OLD = "                          bf16Dw[28], bf16Dw[29], bf16Dw[30], bf16Dw[31]);\n"
TAIL_NEW = TAIL_OLD + '''                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS va=%llx pa=%llx\\n",
                          (unsigned long long)(NvUPtr)bf16Va,
                          (unsigned long long)memdescGetPhysAddr(pKernelFsp->pSysmemFrtsMemdesc, AT_GPU, 0));
                for (bf16Blk = 0; bf16Blk < 64; bf16Blk++)
                {
                    bf16Bnz = 0;
                    bf16Bh = 1469598103934665603ULL;
                    for (bf16J = 0; bf16J < 4096; bf16J++)
                    {
                        NvU8 bf16B = bf16Va[bf16Blk * 4096 + bf16J];
                        if (bf16B) bf16Bnz++;
                        bf16Bh = (bf16Bh ^ bf16B) * 1099511628211ULL;
                    }
                    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS blk%02u nz=%u hash=%llx\\n",
                              bf16Blk, bf16Bnz, (unsigned long long)bf16Bh);
                }
'''
if s.count(TAIL_OLD) != 1:
    print("tail anchor", s.count(TAIL_OLD))
    sys.exit(1)
s = s.replace(TAIL_OLD, TAIL_NEW, 1)
open(P, "w").write(s)
print("patched FRTS map/va/pa")
