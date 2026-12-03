# Driver patches

These diffs are the final state of the guest driver trees used in the
experiments, relative to the matching NVIDIA open-gpu-kernel-modules source.
They contain the experiment harnesses (registry-driven), not a minimal fix.

## Bases

| Patch | Base | File |
|---|---|---|
| `580-gsp.patch` | 580.173.02 | `src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c` |
| `580-fsp.patch` | 580.173.02 | `src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c` |
| `595-gsp.patch` | 595.99.02 | `src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c` |
| `595-fsp.patch` | 595.99.02 | `src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c` |
| `615-gsp.patch` | 615.78.08 | `src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c` |

Apply from the source root:

```
patch -p1 < tools/driver-patches/580-gsp.patch
patch -p1 < tools/driver-patches/580-fsp.patch
make modules -j8
```

The patches add, depending on version:

- `BF16WprCase` / `BF16WprValLo` / `BF16WprValHi` / `BF16WprOnce`: one
  WprMeta/ACR field mutation per boot, applied in
  `kgspPopulateWprMeta_GH100` before the COT send.
- `BF16FmcRace*`: a kernel thread that flips the FMC container header at a
  configured time after the boot parameters are set up (C20).
- `BF16FrtsSys` / `BF16DumpFrts`: force the sysmem FRTS allocation and dump
  the 1 MiB FRTS/vBIOS image.
- `BF16FmcCase` / `BF16FmcVal`: 615 boot-parameter mutations.
- Print sites for the boot layout, GFWI header, FMC error and COT timeline.

`apply/` contains the scripts used to produce these edits incrementally. They
are historical; some assume the harness already exists. The `.patch` files are
the authoritative record. The 2026-12-03 SR hooks are
`apply/patch595_srpte.py` (pre-save PTE swap),
`apply/patch595_srresume.py` (resume-time PTE read/swap) and
`apply/patch595_crashq.py` (crash-queue dump on FMC error).

## Warning

The FRTS probe lineage includes an unsafe variant (`patch595_skipclear.py` +
the delay probe) that leaves the FSP's FRTS location pointing at freed host
memory and caused a host GPF/UAF. Do not run it. The patches are provided for
reproducing the record, not as a supported tool.
