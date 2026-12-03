# GB202 PL3 research — RTX 5090 notes and experiments

This repository records a focused attempt (2026-12-02/03) to obtain **PL3 code
execution** on an NVIDIA RTX 5090 (GB202, `10de:2b85`) and use it to write the
feature-override registers that gate the BF16 issue rate on consumer Blackwell:

- `FEAT_OVR_PLM` — `0x823804`
- `SS0` / `SS1` — `0x82381c` / `0x823820`

These registers are writable only at **PL3** (FMC/ACR/FSP level). Writes from
the host (PL0) and from GSP-RM (PL2) are dropped by hardware.

The work builds on
[shuttie/bf16-unlock-blackwell-research](https://github.com/shuttie/bf16-unlock-blackwell-research),
included as a git submodule under `external/bf16` (pinned at `f8d70e2`, the
2026-11-26 state). That repository documents 87 earlier experiments and the
reverse-engineered boot chain; this work starts from its conclusions and adds
a different bench and a second round of experiments.

## Status

**No reachable software surface produced a PL3 write.** The host-reachable and
GSP-RM-reachable attack surface is closed: the FSP/FMC authenticate every
image the host can supply, WPR2 memory is firewalled, and the FMC parsers we
could reach enforce bounds on every host-controlled field we tried. The full
negative result and evidence are in [`docs/lab-log.md`](docs/lab-log.md) and
[`docs/results.md`](docs/results.md).

The 2026-12-03 supplementary pass tested the remaining cheap surfaces. **C3
is closed for structural pre-auth parsing**: `e_phoff`, the `rm.elf` manifest
offset and the manifest size all draw the same `0xaff` info `0xb` as a byte
flip, so the GSP-RM image is authenticated before its structure is used. The
**SR radix3 page table** accepts a PTE swap made before the GSP save, but a
swap made after the save is rejected by the FMC with `0xa73`; the simple
post-save redirect is closed, leaving only a pre-save controlled-page variant.
The WprMeta **crash queue** stays zero on an FMC error, and **FBDMA/OFA** is
closed (`0x22` times out; `0x8443c0`/`0x84412c` read `0xbadf4100`). PRC knob
reads work over MNOC, but the knob set has no rate/feature knob. **C13 FSP
message-parser fuzzing remains untested and risk-gated** (estimated P(card
needs a power cycle) 10–25%). The two remaining descriptor probes are also
closed: `gspRmDescOffset` accepts unaligned and page-crossing addresses
(`+0x4` and `+0xf80` both boot normally), and the `sizeOfBootloader` limit on
this stack is ≈179.5 MiB (`0x836` above it), not 256 MiB. The bench also hit
a BAR0-dead state after an unclean GSP shutdown; it was recovered without a
power cycle by removing the device and letting the kernel rescan and
re-program its BARs ([`docs/bench-setup.md`](docs/bench-setup.md)). A
bounded **C13-lite read-only pass** then closed the PRC knob space (0–43
valid, 44–65535 `0x1e3`; no rate knob) and opened the InfoROM read service
(BRD/OBD/OEM/IMG/RPR; ≤0x1000 per read, offset ignored). The IMG object is
the InfoROM image (`G005.0000.98.01`) with a devinit-like blob, but
Blackwell has no devinit stage and the live InfoROM role is persistent PRC
state; no write was sent. See [`docs/open-items.md`](docs/open-items.md).

## What this adds over bf16

| Area | This work |
|---|---|
| Bench | Host Secure Boot on; GPU passed through to a KVM guest that loads self-built unsigned open-gpu-kernel-modules |
| Stacks | 580.173.02 (570-generation FMC, code `0x25800`), 595.99.02 (`0x37000`), 615.78.08; 620.73.04 partially (its FSP is immutable ROM) |
| Harnesses | Runtime registry-driven WprMeta/ACR cases, FMC container race, FRTS sysmem probes, 615 boot-parameter ABI cases |
| FMC parsers | 580/595 WprMeta/ACR matrices; exact `gspRmDescSize` check; cross-version FMC replay; C20 container-header race |
| FSP services | CAPS / ROMREAD / INFOROM / SMBPBI / HULK / FW_UPDATE / TNVL / FSP_GSP_COMM / RM_RPC / GMCAPI |
| Other closed surfaces | WPR2 host access, SR/resume, EMEM channel 4, PCI PBI, CC/SPDM, vBIOS/FRTS sysmem image, PMU/engines, SEC2 side-load |
| Offline analysis | Six focused reports under `reports/` and a structured experiment index |

## What we found (short)

- PL3 is a real hardware gate: host and PL2 writes to FEAT/PLM never land.
- The FSP verifies the FMC container with a fused-key binding
  (`0x33` / `0x377` / `0x1db`); changing the container or its hash fails.
- The WprMeta/ACR descriptor built by the host is parsed with bounds on every
  field we could control. 580 and 595 behave equivalently; the older
  570-generation FMC in the 580 stack is **not** looser.
- The FSP consumes the FMC only after the COT hash completes; there is no
  post-hash/pre-consume window (C20).
- FSP runtime services expose almost nothing: CAPS has only subcommand `0x20`;
  ROMREAD is silent; INFOROM returns `0xc2`; SMBPBI, FSP_GSP_COMM, RM_RPC and
  GMCAPI are silent.
- The FSP writes the card's vBIOS/GFWI image into host-writable sysmem at
  ~22 ms after boot args, but the consumer is at most GSP-RM (PL2); tampering
  never produced a clean execution effect.
- Suspend/resume re-verifies the COT hash; `GspFwSRMeta` is HMAC'd.
- EMEM channel 4 (PMU/SOE) is firewalled from both PL0 and PL2.

The full list with evidence pointers is in [`docs/results.md`](docs/results.md).

## Repo layout

```
README.md                this file
LICENSE                  split license: docs CC BY 4.0, tools MIT
docs/
  lab-log.md             the full chronological lab notebook (Chinese, 补1–补24)
  experiment-index.md    structured index of rounds and surfaces
  results.md             closed surfaces and remaining list, with evidence
  bench-setup.md         VFIO bench, stacks, build and recovery
  open-items.md          what was never executed (C3, C13, ...)
  fsp-rpc-notes.md       FSP queue/EMEM/NVDM notes
  fwfile-harness-178.md  firmware-file/harness notes
  gb202-v6-crosscheck.md  register cross-checks
  kexec-unsigned-modules.md  host-side module-signing notes
  sb-attribute-block.md  host Secure Boot attribute experiments
  prior-art-audit-shuttie.md  external prior-art audit
reports/
  vbios-devinit.md       vBIOS/devinit analysis (C42 judged false)
  dma-mmu-mailbox.md     DMA/MMU/mailbox candidates
  feature-delta.md       580/595/610/615 feature deltas
  pmu-engines.md         PMU/FECS/GPCCS/GR engines
  sec-parsers.md         secure-partition parsers and remaining candidates
  prior-art-sweep-2026-12-03.md  public prior-art sweep
tools/
  driver-patches/        our driver diffs and patch scripts
  probes/                FSP/BAR0/PCI/vBIOS probe programs
  analysis/              offline parsers and helpers
  experiments/frts/      archived early FRTS sysmem variants (unsafe; see warning)
harness/
  host/                  host-side runners (FLR, vmup, WPR/C20 harness)
  guest/                 guest-side runners and the gpuopen helper
logs/                    selected dmesg evidence, grouped by experiment
external/bf16/           bf16 submodule (third-party, own license)
```

Paths in scripts are examples from the bench. `<bench-host>`, `<host-port>`,
`<vm-key>` and `<vm-port>` are placeholders; fill in your own.

The lab notebook is in Chinese with English technical terms; the reports and
this README are in English.

After cloning this repository, initialize the submodule:

```
git submodule update --init --recursive
```

## Reproduce

The bench is described in [`docs/bench-setup.md`](docs/bench-setup.md). In
short:

1. Pass the GB202 (`10de:2b85`) to a KVM guest as a VFIO device; the host Secure
   Boot state is irrelevant to the guest.
2. In the guest (Ubuntu 24.04, kernel 6.8), install the NVIDIA
   open-gpu-kernel-modules source for 580.173.02 / 595.99.02 / 615.78.08,
   apply the relevant patch from `tools/driver-patches/`, build
   `kernel-open/nvidia.ko`, and load it with the registry keys the harness
   expects.
3. Run the harness:
   - WprMeta/ACR matrix: `harness/guest/wprrun580.sh`
   - FMC container race (C20): `harness/host/c20run.sh` and
     `harness/guest/c20run580.sh`
   - 595 native probes: `harness/guest/exp595.sh`
4. Recover with host FLR + `vmup.sh` + a stock boot when a boot attempt fails.

## Safety and legal

This is security research on hardware we control (a rented RTX 5090 with an
explicitly disposable VM bench). The repository does **not** include or
redistribute NVIDIA firmware, driver binaries, vBIOS images, or decompiled
firmware. The bf16 submodule is third-party work under its own split license
(CC BY 4.0 documentation; MIT/GPL-2.0 tool sources).

Register poking on a GPU can damage it or the host. Several experimental
driver patches in this repository are unsafe by design — notably the FRTS
`skip-clear` variant, which caused a host use-after-free/GPF. Do not run them
on hardware you cannot lose.

## License

Documentation (`README.md`, `docs/`, `reports/`, `logs/`) is licensed under
CC BY 4.0. Tool source (`tools/`, `harness/`) is MIT. See [`LICENSE`](LICENSE)
and `LICENSES/`. The bf16 submodule keeps its own license.
