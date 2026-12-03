# PMU / FECS / GPCCS / GR / SEC2 engine-surface paths (GB202)

2026-12-03. Read-only source/firmware analysis plus a bench plan. No hardware was
touched by this analysis; every candidate below is specified so it can be run on
the VFIO guest bench (`vm-lab.md`) with the existing recovery ritual
(host `bash /root/vm/vmup.sh` between failed boots).

## 0. Bottom line, up front

The target `FEAT_OVR_PLM` (`0x823804`) is the FEAT-bank write gate, and prior
work already established that it is PL3-write-only at stock
(`0xfffffb8f`, write-protection field `0x8`) and that PL0, PL2 and debugger-class
writes return SUCCESS but are dropped (`/root/research/bf16/specs/02_privilege-and-rate-control.md`,
`.../specs/10_debugger-class.md`). The pre-lock writer is a GPU-side devinit
that runs at 1.16-1.35 s after FLR, before any PL2 master
(`.../specs/05_vbios-and-devinit.md`, `.../experiments/05_fmc-fsp-boot-inputs.md`
05.21); the PMU is the leading candidate but is not proven. VBIOS plaintext
devinit tables carry no FEAT address and are HS-authenticated; the custom-vBIOS
route is a PL2 ceiling.

Therefore no candidate in this report is a credible *direct* unlock on current
evidence. What remains genuinely untested are (i) host-controlled FMC boot
booleans that may change where authenticated code executes, (ii) a host-supplied
engine-ucode container that GSP-RM parses and loads in PL2, (iii) the PMU
reservation layout field in WprMeta, and (iv) the unfinished GR context-patch
write primitive. Their realistic output is a new PL2 input/code primitive or a
decisive negative - not PL3 in one step. The only plausible PL3 chains are:
PMU ucode/devinit executing signed-but-parameter-controlled HS code, or FMC /
RM-Proxy executing host-influenced sysmem code under inst-in-sys.

Ranking (direct PL3/PLM probability vs. value as a stepping stone):

| # | Path | Direct PL3/PLM | New PL2 primitive | Prior coverage | Cost |
|---|---|---:|---:|---|---|
| 1 | `bInstInSysMode` COT boot flag + FMC execution-source test | 2-3% | 15-25% | none in bf16; only an untested idea line in our notes | 0.5-1 day |
| 2 | 615+ `ucodes_ga10x.bin` external bindata (NVUCODES) as host->PL2 engine-ucode input | <1% | 10-20% | recognized only as a static corpus; never tested as runtime input | 1-2 days |
| 3 | WprMeta `pmuReservedSize` (offset 0xF4) tamper | 2-4% | - | absent from both prior harness and our WprMeta matrix | 0.5 day |
| 4 | PMU-devinit inputs: 615 `vbiosOverrideArgs` + `RMExecuteDevinitOnPmu`/`RMDevinitBySecureBoot`/HULK keys | 3-6% | - | C42 broad route covered; these 615+ fields/keys were not | 1-2 days |
| 5 | GR context patch buffer post-use entry rewrite (C11 completion) | <1% | 5-8% | parsed and diffed; the edit/consume test was never run | 1 day |
| 6 | Generic subdevice `GPU_EXEC_REG_OPS` against PMU block / FEAT as PL2 requester | 1-2% | - | debugger-class path tested negative; generic path not | 0.5 day |
| 7 | FSP EMEM/HULK, SEC2 DMEM/EMEM copy windows | 1-2% | - | largely closed by prior C13/11 and SEC2 probes | high risk |
| 8 | C44 variant: call `kgspLoadAndExecuteHsBinary_GA102` directly with host params | 3-6% | 10-15% | C44 observed only the natural RPC event, never host-invoked it | 1-2 days |

Honest statement: if the program needs PL3, the cheapest decisive experiments
are #1 and #3 (one boot each). #2 is the only new *code/data* channel of real
substance; #5 is the only unfinished write primitive. #4 directly targets the
known pre-lock writer but runs into the authentication wall that prior work
already mapped. Strictly by the direct-PL3 column the order would be #4 and #8 (both
3-6%, and both conditional: #4 needs the override accepted, #8 needs a
replayable signed GSP-mask HS image) > #3 (2-4%) > #1 (2-3%) > #6/#7 (1-2%) >
#2/#5 (<1%); the table itself is ordered by expected value per bench day, not
by that number.

## 1. What is already closed (do not repeat)

- FEAT bank PL0/PL2/debugger writes are dropped by the PLM; readback is the only
  oracle (`bf16/specs/02_privilege-and-rate-control.md` lines 111-175,
  `bf16/specs/10_debugger-class.md` lines 76-82).
- PMU real block on GB202 is `0x8f4000` (not the `0x10a000` legacy stub);
  `HWCFG2=0x839387f7`, boot/vector registers blocked, mailbox pair resembles
  SEC2; no measured read path enters it (`bf16/specs/03_register-map.md#pmu-and-cms2`,
  `bf16/experiments/11_falcon-and-gr-window-probe.md` 11.1,
  `bf16/experiments/14_engine-map-census.md` 14.6).
- FECS/GPCCS have no falcon core at the legacy bases; the GR window is empty;
  GR ucode is not host-readable (`bf16/experiments/11...` 11.1/11.2).
- FSP EMEM pointer writes are dropped; SEC2 DMEM starts zero, IMEM blocked,
  PLM reads 0x00000b0f; no GB20x SEC2 booter ships
  (`bf16/specs/03_register-map.md#sec2`, `bf16/specs/01_boot-chain.md` lines
  399-420).
- vBIOS devinit tables/scripts are HS-authenticated and device-bound; plaintext
  tables have no FEAT address; custom vBIOS edits stay at PL2
  (`bf16/specs/05_vbios-and-devinit.md` lines 180-330).
- HULK/FWSECLIC certificate parser is not in the readable 595 quarter
  (`bf16/experiments/26_fwseclic-handler-resolution.md` 26.3).
- Our own closed list: WPR2 host read/write firewall, COT/FMC signature fields,
  FMC container race, SR state, cross-FMC replay (`vm-lab.md`).

## 2. Candidate 1 - `bInstInSysMode`: host-controlled FMC execution-source flag

### Mechanism and evidence

- `GSP_ACR_BOOT_GSP_RM_PARAMS` carries `bInstInSysMode` in 595, 610 and 615.
  In 595/610 the field is at
  `src/nvidia/arch/nvalloc/common/inc/gsp/gspifpub.h:73-74`; in 615 it is at
  lines 77-78 of the same header, which also adds `bIcuEnabled` (line 80) and
  `bScrubCbcSr` (line 84).
- The host builds `GSP_FMC_BOOT_PARAMS` in sysmem and passes its physical
  address to FSP/FMC in the COT as the GSP boot-args offset; it fills every
  field except `bInstInSysMode` (610: `src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:420-470`;
  615: `.../kernel_gsp_gh100.c:493-548`, which sets magic/size at 508-509 and
  `bIcuEnabled`/`bScrubCbcSr` at 547-548).
- The field is never assigned anywhere in 595/610/615 open source (grep:
  only the struct definition and the 615 ICU/scrub assignments). It therefore
  reaches the FMC as zero. The offset differs by branch and was verified by
  compiling the real headers:
  - 595/610: `sizeof(GSP_FMC_BOOT_PARAMS)=88`, `bootGspRmParams` at 0x08,
    `bIsGspRmBoot` at 0x24, `bInstInSysMode` at **0x25**, `gspRmParams` at 0x28.
  - 615: the struct grows to 256 bytes and starts with magic/size/reserved
    (`gspifpub.h:127-149`), so `initParams` is 0x20, `bootGspRmParams` 0x40,
    `bIsGspRmBoot` 0x5C, `bInstInSysMode` at **0x5D**, `gspRmParams` 0x80.
  `NvBool` is `NvU8` (`src/common/sdk/nvidia/inc/nvtypes.h:272`), so the byte
  write is unambiguous.
- The chip HAL disables the mode: `gpuIsGspToBootInInstInSysMode_GB202`
  returns `NV_FALSE` in 580/610/615
  (`src/nvidia/src/kernel/gpu/arch/blackwell/kern_gpu_gb202.c:332-340` 580,
  `...:334-350` 610/615); the 620 host object disassembles to
  `xor eax,eax; ret`. The FMC archive selector has InstInSys variants
  (`kern_fsp_gh100.c:871-920`, `kernel_sec2_gb20b.c:604-668`) but no
  InstInSys bindata exists in 595/610/615 generated archives.
- Inst-in-sys is a real authenticated boot mode: the 595 GSP-RM string table
  carries `NV_FWSECLIC_ERR_CODE_HULK_INST_IN_SYS_VERIFICATION_FAILED`
  (595 `gsp_ga10x.bin` string offset `0xef5118`). HULK/FWSECLIC verifies
  inst-in-sys data, which means the mode has its own verification path and
  possibly a distinct execution/placement rule.

### Why not already covered

Prior bf16 has zero occurrences of `InstInSys`/`inst-in-sys` (grep over the
whole repository). Our notes mention it only as an unopened strategic item
(`vm-lab.md`, 2026-12-03 晚4 补3, item 9: "inst-in-sys ... 从 sysmem 取指，
验证/执行分离可 TOCTOU"), never as a field/offset or a test. The prior
conclusion that "radix3 is only a validation input" was measured for the normal
FMC path; inst-in-sys is precisely the mode that could change which copy is
executed.

### Bench experiment

Use the 615 or 610 stack (580's `GSP_FMC_BOOT_PARAMS` predates the field and
byte `0x25` falls in padding; do not use 580 for the flag).

1. Patch `kgspSetupGspFmcArgs_GH100` after the `bIsGspRmBoot = NV_TRUE` line
   (`kernel_gsp_gh100.c:546-548` in 615; `:456-467` in 610) to set
   `pGspFmcBootParams->bootGspRmParams.bInstInSysMode = NV_TRUE;` (or write the
   mapped boot-args byte directly after setup: **0x25** for 595/610, **0x5D**
   for 615; no struct rebuild needed).
2. Cold boot, capture: FSP `SEND_DONE` status, PBUS scratch `0x14DC`, GSP
   `mailbox0`, `kbifInitLtr`, dmesg, and the FEAT bank/PLM (`0x823800-0x82382c`).
3. Matrix, one boot each, host `vmup.sh` between failures:
   - bInst=1, bIsGspRmBoot=1, stock prod FMC/GSP-RM.
   - bInst=1 + bIsGspRmBoot=0 (proxy branch).
   - bInst=1 + force `bIcuEnabled=1` and `bScrubCbcSr` toggles.
   - Same with the 595 FMC/GspRmBoot images already on the bench
     (`BF16FmcInject`/`BF16BooterInject`), to test whether a different FMC
     parser honors the field.
4. If a boot succeeds with bInst=1, prove the execution source: after COT is
   sent, patch a known log string or entry instruction in the sysmem radix3
   image (the same anchors used in the radix3 TOCTOU work) and see whether the
   patched text appears in GSP-RM output or changes behavior. A clean boot with
   the unpatched text proves execution still uses the earlier copy.
5. If FMC rejects, record the exact mailbox/scratch code and compare with FMC
   error maps (0x821/0x824/0x83e/0x841/0xaff/0x89 family).

### Cost / risk

0.5-1 day: one driver patch + 3-6 boots. Risk is boot failure and FSP dirty
state only; the host card is protected by the VM. Do not run this on the host
bare-metal driver.

### Falsification

- FMC ignores the flag (clean boot; post-COT sysmem patch not consumed;
  FEAT/PLM unchanged) => close.
- FMC rejects with a distinct semantic error for every combination => close,
  unless the error itself names an inst-in-sys verification path that can be
  fed separately.
- If HULK reports `INST_IN_SYS_VERIFICATION_FAILED`, the mode is active but
  authenticated; that is a new oracle and the next question is whether the
  verification input is host-controlled.

## 3. Candidate 2 - 615+ external `ucodes_ga10x.bin` (NVUCODES) as host->PL2 input

### Mechanism and evidence

- From 615 the host loads `ucodes_ga10x.bin` unconditionally for every chip
  family except GB10Y and requires it for a successful GSP boot:
  `src/nvidia/arch/nvalloc/unix/src/osinit.c:1927-1935` (615). In 610/595 the
  same load is gated by the `GR3428ReadUcodesBin` registry dword
  (`src610/.../osinit.c:1914-1924`).
- The host does not parse or verify the file. It wraps the raw bytes in a
  sysmem radix3 descriptor (`kgspCreateRadix3`,
  `src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c:6576-6583`) and passes the
  physical address and size to GSP-RM in `GSP_ARGUMENTS_CACHED.bindataArgs`
  (`src/nvidia/inc/kernel/gpu/gsp/gsp_init_args.h:98-102`;
  `kernel_gsp.c:6229-6233`). Those args live in host sysmem; a patched host
  can repoint `bindataArgs.radix3/size` at any crafted buffer, not just the
  loaded firmware file. GSP-RM registers it as external ucodes through the
  API declared as `bindataRegisterExternalUcodesBin`
  (`src/nvidia/inc/kernel/core/bin_data.h:131-135`; the implementation is in
  the GSP-RM binary, not the open host source).
- Container format (`src/nvidia/src/kernel/core/bin_data_pvt.h:83-113`):
  `u64 magic 'NVUCODES'`, `u32 version`, `u32 numEntries`, `u64 fingerprint`.
  615.78.08: `numEntries=1293`, fingerprint `0x2d38befecdb703a6`; the same
  constant is present in the 615 `gsp_ga10x.bin` at file offset `0x10aeb30`
  (inside `.fwimage`, which starts at file offset 0x40), proving GSP-RM checks
  the pairing. 620.73.04:
  `numEntries=1223`, fingerprint `0x1d258e32fe003951` (constant not found in
  the 620 GSP-RM image by raw scan; treat 615 as the confirmed pairing).
- The entry table starts at offset `0x18` with 24-byte records:
  `{u32 actualSize, u32 compressedSize, u32 reserved0, u32 reserved1,
  u32 flags, u32 relOffset}`. Flags value 4 is `BINDATA_FLAG_EXTERNAL`
  (`bin_data_pvt.h:55-58`), not compressed. 615 has 205 nonzero entries,
  all high-entropy, including two 2 KiB entries at indices 815/816; 620 has
  864 nonzero entries, and includes plaintext 364-byte descriptor blobs at
  offsets `0x7300`, `0x7500`, `0x331500`, etc., followed by high-entropy
  images.
- GSP-RM is the consumer. GSP-RM itself carries the PMU driver keys
  `RmPmuUcodeProfile`, `RmPmuBootstrapMode`, `RmPmuUcodeAddrMode`,
  `RmPmuForcePhysMappings`, `RmPmuSuperSurfaceRPC` (595 `gsp_ga10x.bin`
  strings `0xf4b8d0-0xf4b9b0`) and the GR buffer names `GR_CTX_BUFFER_*`,
  `RmDisableCtxswUcodeFromChiplib`, `RMForceGrUcodeLoad` (595 strings
  `0xf3ae18-0xf3ae80`, `0xf3b158-0xf3b230`). The host RM binary carries the
  external bindata names `GRCTX_UCODE_RISCV_DATA/INST/MANIFEST_{FECS,GPCCS}`
  and `PMU ucode` (615 `nv-kernel.o_binary`, string offsets
  `0x54b4cea-0x54b5c80`, `0x607487c`).
- The external bindata is *not* the FMC image and is not covered by the COT
  hash/signature. The COT covers the FMC container; the GSP init args are
  plain sysmem read by GSP-RM after FMC boot. The only container-level binding
  is the public fingerprint (a hash of filenames, not a signature:
  `bin_data_pvt.h:104-111`), which the host can copy from the file header.
- Engine PKC specifics worth attacking in Phase C: the GA102 HS loader writes
  `BROM_PARAADDR(0)=hsSigDmemAddr`, `BROM_ENGIDMASK`, `BROM_CURR_UCODE_ID`, and
  `MOD_SEL=RSA3K`, then DMAs IMEM (SEC=1) and DMEM (SEC=0), sets BOOTVEC and
  starts the core (`src/nvidia/src/kernel/gpu/gsp/arch/ampere/kernel_gsp_falcon_ga102.c:153-165,351-396`;
  params in `rmgspseq.h:49-64`). The PMU block's `HWCFG2` has PKCBOOT=1
  (`0x839387f7`), so the same BootROM class is likely. If the signature covers
  IMEM code but not the DMEM/placement parameters, a signed PMU/engine image
  plus attacker-selected DMEM is the cleanest engine-code-exec hypothesis; the
  615+ container is the host-controlled source of those images and descriptor
  metadata.

### Why not already covered

Prior bf16 discovered the 615 NVUCODES container and compared it as a static
encrypted corpus (`bf16/experiments/16_crypto-model-compare.md` 16.6,
`bf16/experiments/17_cross-version-corpus-diff.md` 17.2), but never as a
runtime, host-controlled input to GSP-RM; there are zero mentions of
`externalBindata`, `bindataArgs`, or `GR3428` in that repository. The user's
brief specifically asks who loads engine microcode and whether host/PL2 can
substitute it; this is that channel.

### Bench experiment

Build/load the 615 stack in the guest (source already extracted at
`/root/research/gb202/agents/feature-delta/src615`; copy via 9p; the 615
driver package firmware is at
`/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08/firmware/`).

Phase A - is the file actually consumed?
1. Boot stock 615 with the stock `ucodes_ga10x.bin`; confirm GSP-RM ready.
2. Replace the file with 4 KiB of zeroes (same path), boot. If the stack still
   boots to LTR, external bindata is not on the GB202 engine-init path and this
   candidate closes. If it fails at a fingerprint/magic/parse stage, record the
   error and proceed.
2b. Repeat with a crafted sysmem buffer instead of the file: patch
   `kgspSetupGspInitArgs` after `bindataArgs` is filled to repoint
   `radix3/size` at a host buffer containing the stock header and one mutated
   entry. This separates "firmware file replaced" from "GSP-RM trusts the
   pointer/size" and avoids fighting request_firmware caching.
3. Restore, then mutate one header field at a time (magic, version,
   numEntries, fingerprint) and record the boot stage/error. Keep the stock
   fingerprint and mutate one entry's `actualSize`/`relOffset`/`flags` to
   overlap or point out of bounds; watch for GSP-RM panic/Xid and note the
   faulting PC. A controlled GSP-RM heap overrun here is a PL2 primitive.

Phase B - descriptor / profile confusion (620 is richer, 615 is the confirmed
pairing):
4. Use the 620 container with its plaintext descriptors only if the 620 GSP-RM
   stack is built; otherwise use 615 and mutate entry index mapping (point one
   index at another signed entry by swapping `relOffset` values) while keeping
   the fingerprint.
5. For PMU, set `NVreg_RegistryDwords="RmPmuUcodeProfile=N"` for N over the
   profile space (0-15; names in 595 strings: IDLE, CMDMGMT, MNOC, LPWR,
   WATCHDOG, LOW_PRIORITY, TEST, PMGR, DISP, THERM, LOWLATENCY, PERF_DAEMON,
   PERF_CF, LPWR_LP). Boot, read the FEAT bank/PLM, and capture PMU/GSP log
   lines. Any profile that changes the FEAT value or leaves the PLM open is a
   hit; any profile that changes PMU init behavior is a map of the selector.

Phase C - signed-image / parameter split:
6. If a descriptor blob is plaintext (620 offsets above), identify its fields by
   mutating one 32-bit word at a time and observing which engine init fails
   (PMU/FECS/GPCCS). Then try changing only the data/DMEM placement fields
   (`hsSigDmemAddr`/DMEM base/load size/`engineIdMask`/`ucodeId` analogues)
   while keeping the signed code entry. Put a canary in the attacker-selected
   DMEM block and watch whether the engine reads it; the target is signed engine
   code running with attacker-selected parameters.

### Cost / risk

1-2 days: build 615 open modules in the guest (the 595 native stack was already
planned; 615 uses the same layout), 10-20 boots, VM recovery between failures.
Risk: GSP-RM panic, WPR2 dirty state, possible PCIe wedge after repeated
failures (prior experience: only host reboot / `vmup.sh` recovers). No host
filesystem or host driver changes.

### Falsification

- Stock minus ucodes still boots to LTR => external bindata unused; close.
- Any metadata mutation is rejected before use with a signature/fingerprint
  error and the stock file is mandatory => parser route requires a crypto break
  first; keep only the profile-selection test.
- Profile selection has no effect on FEAT/PMU behavior => close the PMU-profile
  part.
- Descriptors are signature-covered or ignored (mutations produce identical
  behavior) => close the parameter-split part.

## 4. Candidate 3 - WprMeta `pmuReservedSize` tamper

### Mechanism and evidence

- The host sets the PMU reservation size in the WPR metadata it hands to the
  FMC: `pWprMeta->pmuReservedSize = kpmuReservedMemorySizeGet(...)`
  (`src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:327`).
- The field is the last u32 before `verified`, at offset `0xF4` of the 256-byte
  `GspFwWprMeta` (`src/nvidia/arch/nvalloc/common/inc/gsp/gsp_fw_wpr_meta.h:203-210`;
  verified by compiling the header: `pmuReservedSize=244`, `verified=248`).
  The comment at lines 40-44 states the PMU memory starts at
  `gspFwWprEnd + frtsSize + pmuReservedSize`; the FMC/ACR lays it out inside
  WPR2.
- The stock size is about 25.3 MiB (`kpmuReservedMemorySizeGet`:
  0x900000 backing store + 0x1040000 surfaces + 0x1000 misc, aligned;
  `src/nvidia/src/kernel/gpu/pmu/kern_pmu.c:65-165`).
- Prior WprMeta harnesses tested sizeOfBootloader/manifest/signature/radix3,
  gspRmDescSize, carveout, target, bootArgs, regkeys and heap sizes, but not
  `pmuReservedSize` (our `vm-lab.md` 晚4 补4 case list; bf16 WprMeta map).

### Why not already covered

Neither our WprMeta matrix nor the prior bf16 WprMeta/parser work contains this
field (grep for `pmuReserved` in bf16: zero hits). It is the only host-sized
WPR2 region tied specifically to the PMU, and it is consumed by the PL3
FMC/ACR before the FEAT lock, which is exactly the PMU-as-writer surface.

### Bench experiment

Extend the existing runtime `BF16WprCase` harness (580 source in guest; port the
same hook to 615 if the 615 stack is used) with a case that writes a value at
`pWprMeta + 0xF4` after `kgspPopulateWprMeta_GH100`. Values: `0`, `0x1000`,
`0x1941000` (stock), `0x2000000`, `0x80000000`, `0xffffffff`. For each:
cold boot, record FSP status, PBUS scratch `0x14DC`, mailbox0, `kbifInitLtr`,
FEAT bank/PLM, and the layout probe (`bf16_layout_probe`); if the boot succeeds,
re-run the PRAMIN/`praminscan` classification over the WPR2 span to see whether
the PMU reservation moved and whether any previously firewalled page becomes
readable.

### Cost / risk

0.5 day, 6 boots, low risk (boot failure / WPR2 dirty). Use `vmup.sh` between
cases.

### Falsification

- FMC rejects all non-stock values with a layout/carveout error (0x8xx) or
  clamps to the stock size; no change in the WPR layout or PMU behavior => the
  field is validated; close.
- If accepted, the interesting signal is a PMU reservation placed outside the
  expected `[frtsEnd, frtsEnd+size)` range, a host-readable WPR2 page, or a
  FEAT/PLM change.

## 5. Candidate 4 - PMU-devinit inputs: 615 `vbiosOverrideArgs` and devinit keys

### Mechanism and evidence

- GSP-RM contains the PMU devinit controls (595 image strings):
  `RMExecuteDevinitOnPmu` (`0xf4df30`), `RmDevinitDmaUseSPA` (`0xf4df48`),
  `RMDevinitBySecureBoot` (`0xf4dfa8`), `RmDisableFbflcnDevinitBoot`
  (`0xef9488`), plus PMU ucode/profile keys (`RmPmuUcodeProfile`,
  `RmPmuBootstrapMode`, `RmPmuUcodeAddrMode`, `RmPmuForcePhysMappings`,
  `RmPmuSuperSurfaceRPC`) around `0xf4b8d0-0xf4b9b0`.
- `RMDevinitBySecureBoot` is documented as executing devinit through
  FWSECLIC's SECURE_BOOT command when IFR is suppressed; default is disabled,
  and setting it to 0 makes the RM boot GSP via SEC2
  (`src/nvidia/interface/nvrm_registry.h:3170-3180`;
  `src/nvidia/src/kernel/gpu/sec2/kernel_sec2.c:98-107`).
- 615 adds a formal host VBIOS override buffer to the GSP init args:
  `vbiosOverrideArgs {pa,size}` (`gsp_init_args.h:104-108`). The open source
  does not populate it (`gpuReadVbiosOverrideRegkeys` is a NOT_SUPPORTED stub
  in `g_gpu_nvoc.h:5922`), but it is in the ABI that GSP-RM 615 parses; a
  patched host can fill it with a sysmem VBIOS image.
- PMU is a Light Secure bootstrap owner (`LSF_BOOTSTRAP_OWNER_PMU`,
  `src/nvidia/arch/nvalloc/common/inc/rmlsfm.h:305`) and the privilege table
  lists "PMU devinit" at PL2 (`bf16/specs/02_privilege-and-rate-control.md:108`).
  The devinit tables/scripts are HS-authenticated and device-bound
  (`NV_UDE_ERR_DEVINIT_{TABLE,SCRIPT,PATCHER}_AUTHENTICATE_DATA_*` plus
  `..._SIGNATURE_DATA_TYPE_DEVINIT`, `..._DEVICE_ID_..._MISMATCH`; 595 strings
  `0xeefa68-0xef0358`), so the plaintext-table edit is expected to fail.

### Why not already covered

The broad C42 route and the devinit-authentication wall are in prior work
(`bf16/specs/05_vbios-and-devinit.md:180-330`), but prior ran 595.91.07 and did
not have (i) the 615 `vbiosOverrideArgs` ABI, (ii) the 615 `bIcuEnabled` /
`bScrubCbcSr` booleans, or (iii) a test of `RMExecuteDevinitOnPmu` /
`RmDevinitDmaUseSPA` / `RMDevinitBySecureBoot` as a runtime matrix. The prior
custom-vBIOS test changed tables the host driver parses; this candidate tests
whether GSP-RM accepts a host VBIOS buffer at all and whether devinit execution
can be moved to PMU.

### Bench experiment

Phase A - registry matrix on the stock 615 stack (no VBIOS edit):
`NVreg_RegistryDwords="RMExecuteDevinitOnPmu=1;RmDevinitDmaUseSPA=1;RMDevinitBySecureBoot=0;RmDisableFbflcnDevinitBoot=1"`
(one key at a time and combined), cold boot, read FEAT bank/PLM and PMU/FSP
scratch, capture dmesg. If any key changes PMU init timing or the FEAT value,
the PMU devinit path is selectable from software.

Phase B - override acceptance:
patch `kgspSetupGspInitArgs` (615 `kernel_gsp.c` around `bindataArgs`) to
allocate a sysmem buffer with the stock vBIOS image (2 MiB PROM image from
`/root/research/gb202/prom_gb202.bin` or the driver-extracted VBIOS), set
`pGspArgs->vbiosOverrideArgs.pa/size`, and boot. Signals: GSP-RM log lines,
fuse error check, devinit timing, FEAT bank/PLM. If the override is accepted,
edit one devinit table entry (no-op) and repeat; then target a register-default
row that feeds the FEAT/PLM path if one can be identified.

Phase C - if Phase B shows acceptance, test the HULK/devinit certificate flags.
The 615 host RM binary carries `RMExecuteDevinitOnPmu` at `0x5434dbf`,
`RmIgnoreHulkErrors` at `0x5434e51`, and `RmActivateHulk`/`RMHulkCertSize`/
`RMHulkCert` at `0x544d328-0x544d346`; test whether a host-supplied certificate
changes the devinit auth result.

### Cost / risk

1-2 days: 615 build + VBIOS buffer plumbing + 5-10 boots. Risk: devinit
authentication failure, boot failure, PMU/FSP dirty state; use `vmup.sh`.
Do not attempt the public no-flash loader on the host bare-metal stack.

### Falsification

- All registry combinations boot identically, FEAT/PLM unchanged, no PMU/FSP
  timing change => the PMU devinit selector is not exposed on GB202.
- Override buffer ignored (identical behavior, no log) => field is dead in the
  open stack; close.
- Edited devinit table rejected at authentication (the expected result) =>
  only a signing/decrypt break reopens it; close for this campaign.

## 6. Candidate 5 - GR context patch buffer post-use rewrite (C11 completion)

### Mechanism and evidence

- The host allocates a 0x9000 GR context patch buffer in FB and maps it into the
  channel VAS; the comment states it is "used to override settings in the
  context after it is restored, things like the global ctx buffer addresses"
  (`src/nvidia/src/kernel/gpu/gr/kernel_graphics_context.c:1204-1250`,
  `:1427-1434`, `:1666-1667`).
- Prior work dumped 287 `{address,value}` entries, showed exactly 10 values
  change after use, and stopped before editing/consuming one
  (`bf16/experiments/03_fecs-and-gr-context.md` 03.5; `bf16/IDEAS.md` C11
  "Next"). The entries look like context-register overrides
  (e.g. `0x0c804000`), not plain memory pointers, but the address space and
  validation are not mapped.

### Why not already covered

The primitive was identified but never exercised; bf16's C11 entry explicitly
lists "rewrite one of the 10 changed values to a valid, then an invalid
framebuffer address; watch the launch, the GSP log, and any Xid" as unrun.
This report adds the engine-side use: if FECS consumes the edited entry, the
write may land in GR context state or, if addresses are not range-checked, in
FB memory belonging to another engine; the long-shot is the PMU reservation in
WPR2 (expect the firewall to block it).

### Bench experiment

1. On the 595 or 615 stack, create a compute context, map/dump the patch buffer
   (BAR1 or the kernel memdesc hook used before), confirm the 287 entries and the
   10 post-use values.
2. Edit one post-use value to a distinguishable canary (a context-default value)
   and run a trivial kernel; read back the buffer and dmesg. Then edit the
   address field to an obviously invalid/out-of-context address and run again;
   record Xid/engine hang.
3. Sweep the address field over small deltas to map whether it is an index into
   the context save area or a real address. If writes land in FB, place a canary
   page in non-WPR FB and point an entry at it.
4. Only after a confirmed write: point an entry at the PMU reservation
   (`gspFwWprEnd+frtsSize`) and at a non-WPR GSP-RM page, watching for a
   readback change via PRAMIN/PMU ports. WPR2 is expected to drop the write.
5. Parallel cheap test: edit a canary word in the host-allocated main context
   image (the 0x377000 dump) and in the golden-context template before a new
   channel is created; check whether the new channel restores the canary or
   ignores/checksums it. This is the same GR-domain ceiling without needing the
   patch-buffer address semantics.

### Cost / risk

1 day; risk of channel hang/Xid and VM restart; no host-card risk beyond the
usual PCIe wedge after repeated engine hangs.

### Falsification

- FECS ignores/validates the edited entry; no canary change; clean or
  crash-only behavior => close the write primitive.
- A working write lands only in the channel's own context buffer (no OOB) =>
  PL2-domain primitive at best; low value for PL3.

## 7. Candidate 6 - Generic `GPU_EXEC_REG_OPS` against PMU/FEAT as a PL2 requester

### Mechanism and evidence

- `NV2080_CTRL_CMD_GPU_EXEC_REG_OPS` (`0x20800122`) accepts arbitrary BAR0
  offsets and read/write ops; on a GSP client it validates the offset then
  forwards the batch to GSP-RM by RPC
  (`src/nvidia/src/kernel/gpu/subdevice/subdevice_ctrl_gpu_regops.c:198-231`).
- Validation is only `offset <= BAR0 size - 4` plus a user allowlist; the
  allowlist is bypassed when `osIsAdministrator()` is true
  (`src/nvidia/src/kernel/gpu/gpu_access.c:1224-1249`). In the guest, root has
  `CAP_SYS_ADMIN`, so any offset in the 16 MiB BAR0 passes guest-side
  validation.
- Prior work used the debugger-class path (`0x83de031d`) and found the FEAT
  write dropped at the PLM and PMU `0x8f4000` boot registers blocked. It did not
  test the generic subdevice path, nor PMU *mailbox/EMEM/CPUCTL* writes, nor
  the self-access rule for an engine the GSP-RM manages.
- PLM self-access rule from prior: "the PLM gates external masters, not an
  engine's own registers. The same PL2 path that cannot write the FEAT bank can
  write the GSP's own Falcon EMEM" (`bf16/specs/02_privilege-and-rate-control.md:175-180`).
  If GSP-RM manages the PMU as one of its engines (the aperture table gives the
  PMU an engine tag and two apertures), its internal PMU accesses may be
  self-access even though host PL0 is blocked.

### Why not already covered

The generic subdevice command and its GSP-RM RPC path were not exercised in
prior work; the debugger class is a different object/session and the prior
conclusion "runs at the caller's level" may not hold for the generic path.
The PMU block is named (`0x8f4000`) but no write probe is recorded.

### Bench experiment

1. Root user-mode tool over `/dev/nvidiactl` (`NV_ESC_RM_CONTROL`): allocate a
   client, `NV01_DEVICE_0`, `NV20_SUBDEVICE_0`, then issue
   `NV2080_CTRL_CMD_GPU_EXEC_REG_OPS` with `hClientTarget=hChannelTarget=0`.
   If the ioctl plumbing is too slow, add a kernel hook calling the same RPC
   after GSP-RM is ready.
2. Read-only batch first: PMU `0x8f4000+{0xf4,0x100,0x104,0x110,0x118,
   0x11c,0xac0,0xac4,0x3c4}`, FECS `0x400000+` same offsets, GPCCS
   `0x410000+`, SEC2 `0x840000+`, FEAT `0x823800-0x82382c`, WPR mask
   `0x1fa7cc`. Compare with host BAR0 reads and with prior blockers.
3. Write tests in ascending risk: PMU mailbox/scratch (readback), PMU EMEMC/D,
   FEAT `0x823804` with 8/32/64-bit and mask variants, PMU `CPUCTL`
   (`0x8f4100`) and `DMATRF` (`0x8f4110/118`) last. A readback change on
   `0x823804` is a direct win; a readback change on PMU EMEM/DMA is a new
   primitive. Stop on any engine hang and recover the VM.
4. If PMU control works, load a canary payload into PMU DMEM (or patch a
   running pointer) and watch for a marker; do not start PMU from reset until
   the access model is understood.

### Cost / risk

0.5-1 day for the ioctl tool (or a kernel hook). Risk: PMU controls power and
clocks; a bad write can hang the GPU and force a host reboot. Read-only phase is
safe; write phase is medium-high risk.

### Falsification

- PMU offsets return blocked/invalid-offset/NOACCESS on the generic path, and
  FEAT readback is unchanged after write => same wall as the debugger path;
  close. The negative is still useful: it proves the PL2 requester model is not
  the missing piece.
- PMU writes work but FEAT still drops => PL2/PMU register access exists, but the
  FEAT gate remains PL3; pivot to PMU ucode/devinit (candidates 2/4).

## 8. Candidate 7 - FSP EMEM/HULK and SEC2 windows (residual, not recommended)

Prior work already established the FSP framing rules, the dropped EMEM pointer
writes, the HULK/PRC response behavior, the missing GB20x SEC2 booter, and the
SEC2 block's read-only DMEM / blocked IMEM (`bf16/specs/01_boot-chain.md:360-420`,
`bf16/specs/03_register-map.md#sec2`, `bf16/specs/10_debugger-class.md`). The
only untested pieces are (i) writing beyond the 1 KiB EMEM channel via a patched
host `_kfspWriteToEmem`/EMEMC offset, and (ii) sending a crafted
`NVDM_TYPE_FSP_GSP_COMM` (0x21) or HULK SECURE_BOOT/devinit payload to FSP.
Both target the root security processor and have a real chance of wedging the
card; the expected result is a bounds/auth rejection, and a positive would be a
PL3+ primitive that is hard to recover from. Not recommended before candidates
1-4 are exhausted. Falsification: FSP returns a NVDM 0x15/0x17 error or ignores
the channel; no state change.

## 8b. Candidate 8 (C44 variant) - drive the GSP HS-binary loader directly

### Mechanism and evidence

- GSP-RM sends `GSP_LOAD_EXEC_HS_BINARY` (0x1027) to the host; the handler
  unpacks `GspLoadExecHsBinaryParams` and calls the HAL. In 610 the handler is
  `_kgspRpcLoadAndExecuteHsBinary`
  (`src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c:446-458`); in 615 it is
  `gmcapiLoadAndExecHsBinary` (`.../kernel_gsp.c:549-554`). Params are at
  `rmgspseq.h:49-64`.
- `kgspLoadAndExecuteHsBinary_GA102` suspends the GSP RISC-V, resets the core,
  programs FBIF, DMAs IMEM (SEC=1) and DMEM (SEC=0) from host physical
  addresses, programs `BROM_PARAADDR/ENGIDMASK/CURR_UCODE_ID/MOD_SEL=RSA3K`,
  sets BOOTVEC, starts the CPU and waits for halt
  (`src/nvidia/src/kernel/gpu/gsp/arch/ampere/kernel_gsp_falcon_ga102.c:310-400`;
  `_kgspSetupPkcParams` at `:153-165`).
- Every input is in the RPC params: source PAs, IMEM/DMEM VA/PA/sizes,
  `hsSigDmemAddr`, `engineIdMask`, `ucodeId`. The host is not limited to
  answering GSP-RM's request; a patched driver can call the handler with its
  own params at a chosen point.
- Prior C44 only tried to catch the natural event and estimated 20-30% event
  probability; it did not invoke the handler. The BootROM PKC check is the gate;
  the open question is whether a signed HS image can be replayed with
  attacker-selected DMEM/parameters, or whether engineIdMask/ucodeId/
  signature-location confusion accepts a signed image under a different
  verification profile.

### Why not already covered

C44 is in our notes and prior art, but only as an observed-event experiment.
Direct host invocation with controlled params is a different surface: it
removes the event probability and makes the PKC/DMEM question testable on
demand.

### Bench experiment

1. Add a debug hook (module parameter or procfs) that, after RmInitAdapter and
   GSP-RM ready, calls `kgspLoadAndExecuteHsBinary_GA102` with a sysmem IMEM
   buffer, a sysmem DMEM buffer, and chosen `hsSigDmemAddr/engineIdMask/
   ucodeId`.
2. Find a signed HS image to replay: scan the GSP-RM/VBIOS corpus for ACR/
   scrubber/booter HS binaries and their descriptors; try each engineIdMask/
   ucodeId pair. A PKC failure is a mailbox/error code; a pass ends with the
   core halted (the function waits for halt).
3. First run DMEM as a canary buffer; after a PKC pass, check whether the
   signed code reads it (host log, mailbox, or memory effect). Then try a
   signed image plus attacker-selected DMEM payload/parameters.
4. If an HS-signed execution is achieved on the GSP core, test whether it can
   write the FEAT bank/PLM (it runs in the GSP core's HS mode, not the same as
   the FMC, but is the closest PL3-class execution reachable from the host).
5. Keep a recovery path: a bad invocation resets the GSP-RM, may wedge the
   channel; use `vmup.sh`.

### Cost / risk

1-2 days (driver hook + corpus search + several boots). Risk: GSP reset/panic,
WPR2 dirty state, PCIe wedge after repeated failures; VM only.

### Falsification

- No replayable signed GSP-mask HS binary exists in the corpus, and PKC fails
  for every engineIdMask/ucodeId combination => close until a signed image
  leaks.
- A PKC pass but DMEM is verified or ignored => the DMEM-parameter attack is
  closed; the loader remains an oracle for engine ID/key selection.
- Any invocation kills GSP-RM irrecoverably before halt => deprioritize.

## 9. Direct answers to the brief's questions

(a) Who loads PMU/FECS/GPCCS microcode on GB202, and what checks exist?
In GSP mode the host RM does not load engine microcode: the open GR code only
allocates/maps buffers and creates the golden channel via RPC; the host PMU
module only reserves WPR2 memory and decodes logs
(`src/nvidia/src/kernel/gpu/gr/kernel_graphics.c:465-513`,
`src/nvidia/src/kernel/gpu/pmu/kern_pmu.c:65-165`). The evidence that GSP-RM is
the loader is indirect but consistent: the host GR code has no ucode load
calls; GSP-RM contains `RmPmu*`, `GR_CTX_BUFFER_*`,
`RMForceGrUcodeLoad`, and `RmDisableCtxswUcodeFromChiplib`, and the 615 host RM
binary carries the `GRCTX_UCODE_RISCV_*` bindata names and `PMU ucode`; the
runtime confirmation is Candidate 2 Phase A. From
615 the engine ucode ships as the host-supplied NVUCODES container
(`osinit.c:1927-1935`, `kernel_gsp.c:6576-6583`, `bindataArgs`), which is not
covered by the COT/FMC signature and whose only pairing check is a public
fingerprint. The container payloads are high-entropy (encrypted/LS-signed);
the plaintext metadata/descriptors and the index mapping are host-controlled.
The hardware checks are the falcon HS/PKC configuration: the PMU block reads
`HWCFG2=0x839387f7` (HS=1, PKCBOOT=1, RISCV=0, BOOT_FROM_HS=0 by the public
bit layout), and the GSP/engine `RESET_PRIV_LEVEL_MASK` at block+0x3c4 governs
who may reset/control the core. A controlled PL2 could, in principle, drive the
loader; a host cannot substitute engine IMEM directly because the engine's
own HS/PKC gate applies.

(b) PMU as PLM re-lock writer.
The PMU is the leading pre-lock writer candidate, but prior timing shows the
writer is a GPU-side devinit at 1.16-1.35 s after FLR, before any GSP-RM (PL2)
master exists; FSP register activity is not visible at that instant. PMU is a
Light Secure bootstrap owner and can execute devinit
(`LSF_BOOTSTRAP_OWNER_PMU`; GSP-RM `RMExecuteDevinitOnPmu`), and its real block
is `0x8f4000` (legacy stub `0x10a000`). Host PL0 paths into it are blocked, and
the FEAT gate is PL3-only. The untested PL2-reachable interfaces are the
generic `GPU_EXEC_REG_OPS` RPC to GSP-RM (self-access question), the NVUCODES
PMU profile/descriptor channel, and the WprMeta PMU reservation size. None has
yet been shown to write FEAT; the realistic chain is PL2 -> PMU ucode/DMEM
control -> PMU devinit/HS code, not a direct PL2 register write.

(c) GR context patch buffers / golden context / context switch.
The patch buffer is a host-allocated 0x9000 FB buffer mapped into the channel
VAS and applied by FECS after restore; prior found 287 address/value entries
and 10 post-use value changes but never edited one. The golden context is
created by host RM via a golden channel (`kernel_graphics.c:465-513`) and is
consumed by GSP-RM; the host does not hold its code. The per-channel main
context image is host-allocated FB (prior dumped a 0x377000 image), so a host
write to a channel's main image (and, if its buffers are host-allocated, to the
golden template) is a second untested GR-state injection path. GR ctxsw ucode itself is loaded
by GSP-RM (GRCTX_UCODE_RISCV_* labels, `GR_CTX_BUFFER_*`); a controlled PL2 can
DMA/patch engine DMEM, while the host cannot because the FECS/GPCCS blocks are
absent/blocked. The expected ceiling of all three is a PL2 GR-domain write or
state injection, not PL3, unless a patch entry can target WPR2/PMU and the FECS
requester bypasses the WPR firewall.

(d) SEC2 partition boot commands and EMEM/DMEM windows.
GB202 in GSP mode does not use a SEC2 booter; the block exists but DMEM is
zero, IMEM is blocked, and its PLM is read-all/write-none by the measured
decode. The host-visible EMEM channel is a 1 KiB fixed-offset window
(`EMEMC offset 0` in the driver, `_kfspWriteToEmem`/`_ksec2ConfigEmemc`), with
the FIFO head/tail host-controlled. A patched driver can write beyond the
channel or set a different EMEMC offset, but there is no evidence that EMEM
aliases SEC2 IMEM/DMEM, and prior FSP EMEM pointer writes were dropped. Treat
this as a high-risk root-processor fuzz target, not an engine-code path.

(e) inst-in-sys.
On GB202 the HAL returns false in 580/595/610/615 and 620's compiled HAL is
`xor eax,eax; ret`; there is no InstInSys bindata in 595/610/615; the host never
sets `bInstInSysMode`. The field is nonetheless in the host-built FMC boot
arguments (offset 0x25 in 595/610, 0x5D in 615) and is not hashed/signed by the
COT. It is a real
authenticated mode (HULK `INST_IN_SYS_VERIFICATION_FAILED`). Setting it is a
cheap, decisive experiment: if FMC honors it, engine/GSP instruction fetch may
move to host-writable sysmem, reviving the radix3 TOCTOU at the execution layer;
if FMC ignores or rejects it, the mode is dead for retail GB202.

## 10. Recommended order

1. Candidate 1 (bInstInSysMode), one build + 3 boots. Cheapest chance to change
   the execution layer; fully falsifiable.
2. Candidate 3 (pmuReservedSize), one build + 6 boots. Direct PMU layout input
   to PL3 FMC; no prior coverage.
3. Candidate 6 read-only phase (generic regops PMU/FEAT requester map), 0.5 day.
   Determines whether PL2 self-access to the PMU exists before any risky writes.
4. Candidate 2 Phase A (ucodes consumption/fingerprint/metadata fuzz), 1-2 days.
   The only new code/data channel; start with the zero-file and header fuzz.
5. Candidate 5 (patch buffer edit), 1 day, only after 1-3 give a PL2 primitive
   or a read oracle to aim at.
6. Candidate 4 (PMU devinit registry/override), 1-2 days, only if 615 stack and
   a VBIOS buffer are already working.
7. Candidate 8 (direct HS-binary invocation), 1-2 days, if a signed GSP-mask
   image can be found in the corpus; this is the most direct host-reachable
   HS/PL3-class execution question still open.
8. Candidate 7 not recommended unless a sacrificial card/VM policy allows root
   processor fuzzing.

Decision logic: if 1 or 2 yields a host-influenced execution layer, the next
step is a post-auth sysmem patch (prove execution, then place a PL2 payload).
If 3/6 yields a PMU/engine write, aim it at the PMU reservation and FEAT and
measure requester behavior. If 2 yields only a parser crash, convert it into a
controlled GSP-RM heap overwrite before spending on engine descriptors.

## 11. Evidence index (most load-bearing)

- 595/610 `gspifpub.h:73-74`; 615 `gspifpub.h:77-78,80,84`;
  `kernel_gsp_gh100.c:546-548`; bInst offset 0x5D in 615, 0x25 in 595/610
  (compiled from the headers).
- 615 `osinit.c:1927-1935`; `kernel_gsp.c:6576-6583,6229-6233`;
  `gsp_init_args.h:98-108`; `bin_data_pvt.h:55-58,83-113`.
- 615 `gsp_fw_wpr_meta.h:203-210`; `kernel_gsp_gh100.c:327`;
  610/615 `kern_pmu.c:65-165`.
- 615 `subdevice_ctrl_gpu_regops.c:104-235`; `gpu_access.c:1223-1249`.
- 615 `kernel_graphics_context.c:1204-1250,1427-1434,1666-1667`.
- 615 `kernel_gsp_falcon_ga102.c:153-165,310-400`; `rmgspseq.h:49-64`;
  RPC handler 610 `kernel_gsp.c:446-458`, 615 `kernel_gsp.c:549-554`.
- `rmlsfm.h:125-153,253-263,305`; `dev_falcon_v4.h` HWCFG2 bits 0-18 and
  `RESET_PRIV_LEVEL_MASK 0x3c4`.
- 595 GSP-RM strings: `RMExecuteDevinitOnPmu 0xf4df30`,
  `RmDevinitDmaUseSPA 0xf4df48`, `RMDevinitBySecureBoot 0xf4dfa8`,
  `RmPmuUcodeProfile 0xf4b9b0`, `RmPmuBootstrapMode 0xf4b8e8`,
  `RmPmuUcodeAddrMode 0xf4b900`, `RmPmuForcePhysMappings 0xf4b918`,
  `GRCTX_UCODE_* 0xf3ae18-0xf3ae80`,
  `HULK_INST_IN_SYS_VERIFICATION_FAILED 0xef5118`.
- 615 `gsp_ga10x.bin` file offset `0x10aeb30` = fingerprint
  `0x2d38befecdb703a6`; 615 ucodes header count 1293, 205 nonzero entries.
- 620 ucodes header count 1223, 864 nonzero entries, plaintext descriptors at
  0x7300/0x7500/0x331500.
- Prior-art locks: `bf16/specs/02_privilege-and-rate-control.md`,
  `bf16/specs/03_register-map.md`, `bf16/specs/05_vbios-and-devinit.md`,
  `bf16/specs/10_debugger-class.md`, `bf16/experiments/03_fecs-and-gr-context.md`,
  `bf16/experiments/11_falcon-and-gr-window-probe.md`,
  `bf16/experiments/14_engine-map-census.md`,
  `bf16/experiments/16_crypto-model-compare.md`,
  `bf16/experiments/26_fwseclic-handler-resolution.md`.
