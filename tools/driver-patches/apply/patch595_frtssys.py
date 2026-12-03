#!/usr/bin/env python3
# Force-enable the FRTS sysmem copy in PF_KERNEL_ONLY/VF mode via BF16FrtsSys=1,
# and use the existing kernel mapping for the FRTS dump.
import sys

P1 = "/root/src595/src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c"
s1 = open(P1).read()
if "BF16FrtsSys" not in s1:
    OLD = "    if (!pKernelFsp->getProperty(pKernelFsp, PDB_PROP_KFSP_DISABLE_FRTS_SYSMEM))"
    NEW = ("    if (((osReadRegistryDword(pGpu, \"BF16FrtsSys\", &data) == NV_OK) && (data == 1)) ||\n"
           "        !pKernelFsp->getProperty(pKernelFsp, PDB_PROP_KFSP_DISABLE_FRTS_SYSMEM))")
    if s1.count(OLD) != 1:
        print("cond anchor count", s1.count(OLD))
        sys.exit(1)
    s1 = s1.replace(OLD, NEW, 1)
    open(P1, "w").write(s1)
    print("patched FRTS sysmem enable condition")
else:
    print("FRTS sysmem condition already patched")

P2 = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s2 = open(P2).read()
lines = s2.splitlines(True)
out = []
changed = 0
for line in lines:
    if "memdescUnmapInternal(pGpu, pKernelFsp->pSysmemFrtsMemdesc, 0);" in line:
        changed += 1
        continue
    if "memdescMapInternal(pGpu, pKernelFsp->pSysmemFrtsMemdesc" in line and "memdescGetKernelMapping" not in line:
        line = line.replace(
            "memdescMapInternal(pGpu, pKernelFsp->pSysmemFrtsMemdesc, TRANSFER_FLAGS_NONE)",
            "(NvU8 *)memdescGetKernelMapping(pKernelFsp->pSysmemFrtsMemdesc)")
        changed += 1
    out.append(line)
open(P2, "w").write("".join(out))
print("patched dump mapping, changes", changed)
