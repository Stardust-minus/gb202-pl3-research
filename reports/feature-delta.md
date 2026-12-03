# Feature-delta mining: 595 / 610 / 615 (+ 620) vs 580 — PL3 / secure-partition relevance

2026-12-03. Read-only source analysis, no hardware runs. Focus: features/configuration modes that
change verification, WPR/partition/firewall semantics, or hand host-controlled state to PL3/secure
firmware. Prior bench state and prior art are assumed (vm-lab.md, prior-art-audit-shuttie.md).

## Trees and method

- `/root/research/gb202/src580p` = 580.173.02, `/root/research/gb202/src595` = 595.99.02 (both local).
- `/root/research/gb202/agents/feature-delta/src610` = 610.43.03, `src615` = 615.78.08 (shallow clones).
- Fetched into `src615`'s object store for `git diff`: 580.173.02, 595.99.02, 610.43.03, 615.78.08, 620.73.04.
  Commands below use `git show <tag>:<path>`; absolute tree root is
  `/root/research/gb202/agents/feature-delta/src615`.
- 615/620 `.run` packages are local: `/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08`,
  `/root/research/gb202/driver620/NVIDIA-Linux-x86_64-620.73.04`.
- Diff scale in `src/nvidia`: 580→595 956 files/456k insertions, 595→610 775/517k, 610→615 844/607k.
  Most of that is generated bindata, Rubin support, CPER/event/logging and refactors; this report
  filters for security-relevant deltas and says so explicitly.

Bench result supplied by the coordinator (native 595.99.02): setting `bInstInSysMode=1` in
`GSP_ACR_BOOT_GSP_RM_PARAMS` boots normally and WPR2 registers are byte-identical to `=0`
(BAR0 0x1FA824/28/2C = 07e75e00 / 07f4a000 / 000ffff0); the 595 driver source never sets the field.
We therefore treat inst-in-sys as **falsified/dead on GB202** and do not rank it.

## Ranked candidates (probability = chance of a PL3 or direct PLM-relevant primitive, not chance of a
## useful experiment; the latter is usually much higher)

| # | Candidate | First version | Type | P(PL3/PLM primitive) |
|---|---|---|---|---|
| C1 | `GSP_FMC_BOOT_PARAMS` magic/size trust boundary (unhashed, host sysmem, PL3 parser) | 615 | PL3 parser / TOCTOU | 5–10% |
| C2 | Force CC mode on non-CC GB202: PMC scratch CC bit + CC regkeys + CC FMC + SPDM partition | 580 (register), 615 (SPDM/CC image) | PL3 gateway + secure-partition channel | 3–5% (reach SPDM ~15–25%) |
| C3 | FSP DMEM log download command 0x06 (new FSP command, host-triggerable) | 615 | secure-partition read / info leak | <1% direct, ~10–15% useful leak |
| C4 | External `ucodes_ga10x.bin` bindata (new mandatory host firmware blob → GSP) | 610 | ucode integrity / PL2, possibly secure engine | 2–4% |
| C5 | `RmGspPagingConfig`: demand-paged GSP-RM code/data/stack/WPR heap | 615 | PL2 integrity/layout | 1–2% |
| C6 | New FMC behavior flags: `bIcuEnabled`, `bScrubCbcSr`; 620 `flags`/SEC2 side-load/TDISP bool | 615/620 | latent FMC modes | <2% |
| C7 | 620 BMSAI forced-mode mismatch + `RmBmsaiAllowRdma` BAR1 exception | 620 | BAR/vidmem/firewall mismatch | 1–3% |
| C8 | Force SRIOV / vGPU GSP plugin offload + GMCAPI plugin bootload | 595/615 | PL2 plugin partition | <1–2% |

Residual old surfaces (not deltas, not covered by notes; lower confidence): `GspFwWprMeta.verified`
and FMC-params `target`/`gspRmDescOffset`, `RM_INST_LOC_4` FW_SEC_LIC/FLCN buffer placement.

### Direct answers to the four questions

- (a) Real security-relevant deltas vs refactors: the genuine new host-controlled inputs are 615's FMC
  boot-params magic/size/ICU/scrub fields, 610's external `ucodes_ga10x.bin`, 615's paging config and
  FSP DMEM log command, and 620's BMSAI/flags/TDISP fields. The bulk of 595/610/615 churn (Rubin
  support, CPER/op-event/OOB logging, health/timeout classification, GMCAPI/NVKV/event bus, MCTP
  header refactor, GSP init-arg ABI hygiene, SR-region refactor) does not change verification or
  privilege. No new registry key skips COT/FMC hash/signature or WPR validation.
- (b) New keys/modes: `RmGspPagingConfig`, `RmConfidentialCompute` (bits incl. BMSAI/DEV),
  `RmConfComputeSpdmPolicy`, `RmConfComputeForceBmsaiCapable`, `RmBmsaiAllowRdma`,
  `RmNvlinkEncryption*`/qual mode, `RmCCUnprotectedVidmemSizeInMB`, `RmTdisp*` (Rubin),
  `RmSec2SpdmHeartbeatForceDisable`, `EnableDebuggerInterface`, `RMSetSriovMode`,
  `RmEnableVgpuGspSingleVmMode`, plus logging/health keys. None is a documented "skip auth" switch.
  The most direct CC switch is not a key at all: the host-writable PMC scratch CC bit (C2).
- (c) CC on non-CC silicon: the driver's CC decision trusts a host-writable PMC scratch bit, so the
  full CC driver path (CC FMC selection, SPDM enable/session, CC regkeys, encrypted queues, BAR
  blocking) can be forced driver-side. Whether the signed CC FMC/SPDM partition accepts it on a
  non-CC fuse is the open question; prior 0x8f was obtained with CC driver state/regkeys off, so it
  is not yet a falsification. CC mode changes memory placement (VID vs NCOH FW_SEC_LIC/FLCN buffers),
  BAR access policy and queue encryption; no source evidence that it relaxes the WPR firewall.
- (d) Least-audited 595/610/615-only features: 615 FMC ABI (C1/C6), 610 ucodes blob (C4), 615 paging
  (C5), 615 DMEM log (C3), 615 vGPU single-VM/plugin bootload (C8), 620 BMSAI (C7).

---

## C1. 615+ FMC boot-parameter magic/size: a new host-controlled length parsed at PL3

**1) Mechanism / evidence.**
- 615 writes a new 256-byte ABI to the FMC boot buffer:
  `src/nvidia/arch/nvalloc/common/inc/gsp/gspifpub.h:127-149` (`NV_ABI_STABLE GSP_FMC_BOOT_PARAMS`,
  `magic` at :130, `size` at :131, magic value `'FMC '` at :129; new `bIcuEnabled` :80,
  `bScrubCbcSr` :84). 610 has the same function but **no** magic/size (`610 gspifpub.h:115-122`).
- Driver fills it: `src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:506-509`
  (`ct_assert(sizeof==256)`, portMemSet, magic, `size=256`), :514 regkeys, :547-548 new bools.
- The struct lives in host sysmem and its PA is handed to the GSP/FMC:
  `kernel_gsp_gh100.c:805-818` writes `pGspFmcArgumentsDescriptor` PA into falcon mailbox0/1; the
  same PA is in the COT payload (`gspBootArgsSysmemOffset`, `inc/kernel/gpu/fsp/kern_fsp_cot_payload.h`).
- COT covers FMC hash/publicKey/signature but **not** the content of the boot params: the payload header
  is unchanged 595→615 (empty diff for `kern_fsp_cot_payload.h`) and only carries the PA. Host can
  mutate magic/size after COT, including with the existing race-thread harness.
- 620 keeps magic/size and adds a `flags` dword (`SEC2_UCODE_SIDE_LOAD` bit0) and `gspTdispParams`
  (`620 gspifpub.h:60,91,134,143-144,162`), so the same parser exists in the newest branch.

**2) Why not already covered.** Prior WprMeta matrix mutated contents of the WprMeta struct and
descSize; cross-FMC tests used 595 FMC and 580/595 structs. Nobody has fuzzed the new 615 magic/size,
and prior TOCTOU work targeted radix3/FMC container, not this post-COT buffer. This is the
closest analogue to the Ada C39 "trusted length" class in a Blackwell PL3 parser.

**3) Bench experiment.** Preferred: native 615.78.08 stack (firmware/source already local).
Add `BF16FmcParamsCase` to mutate `pKernelGsp->pGspFmcArgumentsCached`:
- magic: 0, `0x464d4320` (big-endian "FMC "), valid → error oracle; expect early FMC/PBUS error.
- size: 0, 1, 0xF8, 0x100, 0x108, 0x200, 0x1000, 0xFFFF with valid magic.
- reserved fields set non-zero (does FMC validate?) and a legacy layout (magic=0,size=0) to test
  whether 615 FMC accepts the 610 layout (ABI downgrade).
- race: extend the existing BF16 race thread to flip `size` 0x100↔0xFFFF around COT and during FMC
  start (no hash covers it).
Observables: `NV_PGSP_FALCON_MAILBOX0`, PBUS scratch `NV_PBUS_SW_SCRATCH_GSP_FMC_ERROR` (variant/
partition/payload per `arch/nvalloc/common/inc/gsp/gsp_fmc_error_code_formatting.h`), dmesg,
retry count, LTR, WPR2 regs (0x1FA824/28/2C), whether the GPU wedges.
Fallback without a 615 stack: inject 615 FMC (+615 booter if needed) into 580/595 with the existing
BF16FmcInject/BooterInject harness, hand-build the 256-byte 615 layout in a dedicated sysmem memdesc,
and point both COT `gspBootArgsSysmemOffset` and falcon mailbox0 at it. 615 FMC is same-chip/prod-key;
the 595 experiment proved FSP accepts same-key cross-version FMC, so 615 is expected to be accepted
too (untested), but FMC/booter version coupling (0x841/0xaff) should be expected unless the 615
booter is also injected.

**4) Cost / risk.** Medium: 615 native stack or two firmware injections + harness. Only VM/GPU hangs;
use host `vmup.sh` between failed FMC runs (FSP dirty state gives false 0x177). No host hardware risk.

**5) Falsification.** magic wrong and size≠256 all return a clean, distinct FMC error before any
DMA/GSP boot; no value changes timing/error class; race never produces a non-error outcome. Then the
field is validated and this candidate is closed.

---

## C2. Forcing the CC boot path on a non-CC GB202 (question c)

**1) Mechanism / evidence.**
- The driver decides CC purely from a **host-writable PMC scratch register**:
  `gpuIsCCEnabledInHw_GB100` reads `NV_PMC0_PRI_BASE + NV_PMC_ZB_SCRATCH_RESET_2_CC`
  (`src/nvidia/src/kernel/gpu/arch/blackwell/kern_gpu_gb100.c:1149-1155`). Register is
  `NV_PMC_ZB_SCRATCH_RESET_2(4) = 0x580 + 4*4 = 0x590` (`src/common/inc/swref/published/blackwell/
  gb100/dev_pmc_zb.h:28`); `NV_PMC0_PRI_BASE = 0` for GB202 (`.../gb202/hwproject.h:27`). It is marked
  RW-4A; 580 has the same register/bits (`.../gb100/dev_boot_addendum.h:27-36`), 595/615 add ZB naming,
  620 adds BMSAI bits 7/8 (`dev_pmc_zb_addendum.h:40-45`).
- With bit0 set, `ConfCompute` construct sets `PDB_PROP_CONFCOMPUTE_ENABLED`
  (`conf_compute.c:105-109`), the GB100 capability check only rejects debug boards
  (`conf_compute_gb100.c:196-214`), so `PDB_PROP_CONFCOMPUTE_CC_FEATURE_ENABLED` is set (:193).
  `gpuIsCCFeatureEnabled` then drives: CC FMC selection (`kern_fsp_gh100.c:838-844`), SPDM enable,
  message-queue encryption (`gsp/message_queue_cpu.c:80`), CC key derivation, BAR blocking
  (`bus/arch/maxwell/kern_bus_gm107.c:394-405`), OOB/crashdump disabling, and
  `confComputeInstLocOverrides` (`conf_compute.c:60-76`) which moves all allocations to VID except
  FW_SEC_LIC/FLCN ucode buffers to NCOH.
- The 615 FMC boot params carry CC `regkeys` (:514) and, when SPDM is enabled, a host-chosen
  `gspSpdmParams.target/payloadBufferOffset/payloadBufferSize` (:565-575). The SPDM partition boot is
  gated on mailbox0 == `0x59D3B007` (`inc/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:683-740`,
  `arch/nvalloc/common/inc/spdm/rmspdmtransport.h:34`); then the host drives SPDM messages and CC key
  derivation, then writes `0x59D35DED` (:738).
- 580/595/610 have the same driver logic; the gap is empirical, not new code. Prior CC test selected
  the CC FMC archive (`BF16FmcSel=2`) but left `CONFCOMPUTE_ENABLED`/`CC_FEATURE_ENABLED` false, so
  SPDM was never enabled/used and `regkeys` stayed 0. The documented 0x8f is consistent with
  "SPDM partition not booted / CC not initialized", not proof that CC is impossible on this card.
- CC mode does **not** obviously relax WPR: it adds VID placement, NCOH FW_SEC_LIC/FLCN buffers,
  BAR blocking, encrypted queues, and the SPDM partition. Whether firewall/WPR behavior changes is
  exactly what the experiment must measure. `RmForceBarAccessOnHcc=1` + DEV scratch bit makes the
  driver skip CC BAR blocking (old key, 580+; `bus/kern_bus.c:239`), which is a host/driver-vs-firmware
  mismatch worth testing.

**2) Why not already covered.** Notes explicitly stop at "CC FMC 0x8f likely CC fuse/environment
missing, not pursued"; no test set the scratch CC bit, CC regkeys, SPDM policy, or enabled the CC
driver state. This is the direct answer to (c).

**3) Bench experiment.** Cheap on the existing 580/595 stack:
- Read BAR0+0x590 with `bar0read`; write bit0 (CC), bit1 (DEV), bit2 (FIREWALL in 595+), read back
  immediately before `open("/dev/nvidia0")` (lazy init) so the driver's construct sees it.
- Registry (semicolon-separated): `NVreg_RegistryDwords="RMConfidentialCompute=1"` (enabled) and
  variants `=3` (enabled+dev), optionally `RmForceBarAccessOnHcc=1`. `RmConfComputeSpdmPolicy=1`
  forces SPDM where supported. Do not set `BF16FmcSel` so the driver selects the CC FMC naturally.
- Matrix: {scratch 0,1,3,5,7,0x41} × {regkey 0,1,3} × {SPDM policy default,1}; repeat on 580 prod,
  595, and 615 FMC.
- Observables: dmesg "CC mode is enabled by HW", "SPDM is enabled by default", "GSP-FMC reported an
  error prior to SPDM boot: 0x..", "Failed to establish session with SPDM Responder", mailbox0
  (`0x59D3B007` = SPDM boot success), FMC/PBUS error, LTR, WPR2 regs. If SPDM establishes, then test
  `gspSpdmParams` offset/size mutation and SPDM payload fuzzing (host-chosen PA/size into a secure
  partition) and `RmForceBarAccessOnHcc` BAR1/PRAMIN reads during CC.
- Also fuzz `initParams.regkeys` known bits: 0=CC, 1=EARLY_INIT (never set by driver), 2=DEV_MODE,
  5:3=MULTI_GPU (PPCIe/NVLE), 6=NVLink encryption, 9/10=615 standalone/qual (definitions in
  `arch/nvalloc/common/inc/gsp/gsp_proxy_reg.h`). Unknown bits 7/8/11-31 are worth a single-bit sweep.
- Expected observable for a real firmware CC acceptance: mailbox0 transitions to 0x59D3B007 and SPDM
  logs appear; a fuse rejection leaves 0x8f/other before session.

**4) Cost / risk.** Low on 580/595 (one BAR0 write + registry + one boot per case). Risk: failed CC
boots poison FSP state → vmup per run; possible GPU wedge/PCIe lockup with repeated failures; no host
hardware risk. BAR0 write may be ignored/locked—verify readback.

**5) Falsification.** Scratch bit does not stick, or driver still logs CC disabled; FMC always returns
the same 0x8f regardless of scratch/regkeys/SPDM; mailbox0 never reaches 0x59D3B007; no change in
WPR2 regs, BAR behavior, or dmesg. Then CC-on-non-CC is fuse-gated and this path is closed.

---

## C3. New 615 FSP DMEM log download command (0x06): host-triggerable FSP read

**1) Mechanism / evidence.** 615 adds an MCTP/NVDM "download log" command to the GB100 FSP HAL:
`src/nvidia/src/kernel/gpu/fsp/arch/blackwell/kern_fsp_gb100.c:58` (`NV_DEFINED_DOWNLOAD_LOG_COMMAND
0x06`), `:73` (4096-byte host buffer), `:357-430` (`_kfspGatherDmemLog_GB100`: sends request,
sessionId 0xFF for new session, FSP returns up to 52 bytes at a time in
`MctpVdmIanaDownloadLogResponseV1`, host accumulates; length bounded to 52, packetSize minimum
checked). It is called from `kfspDumpDebugState_GB100` (:224-280), which is used by GB202
(`generated/g_kern_fsp_nvoc.c:585-594`: GB100/GB202 map to `kfspDumpDebugState_GB100`). Call sites
include FSP secure-boot failure and FMC-error paths in `kernel_gsp_gh100.c` (:762/:995/:1041).
- 595 has no such command; 620 retains it unchanged. The command is a new parser input to FSP, the
  secure partition that authenticates/decrypts FMC—more privileged than PL3.

**2) Why not covered.** New in 615, absent from notes/prior art. Prior log work only considered GSP
logs (`RmGspPreserveUnloadLogs`) and libos log copy, not an FSP DMEM dump command.

**3) Bench experiment.** On 615 native, force an FMC failure (e.g., WprMeta descSize=0x2000 or a bad
COT/FMC) so `kfspDumpDebugState_HAL` runs; capture the "DMEM Log:" hex from dmesg. Search the 4096
bytes for FMC container header/plaintext, the 97-byte prod key, RISC-V code patterns, and FSP boot
strings. Then (optional) patch the driver to issue command 0x06 on demand, loop sessions/varint
sessionId, and fuzz messageVersion/command/lengths on a scratch GPU. Expected: log text/error codes;
the valuable outcome is any FMC plaintext/key material, which would unblock the SR/PL3 write problem.

**4) Cost / risk.** Low–medium: 615 stack + failure boots. Risk: FSP hang → vmup, PCIe wedge with
repeated attempts; malformed commands could disturb FSP boot. No host risk.

**5) Falsification.** Command times out/unsupported on this FSP, log contains only ASCII boot
messages, repeated sessions do not expose new regions, and fuzzed headers are rejected cleanly.

---

## C4. New 610+ external `ucodes_ga10x.bin` bindata passed to GSP

**1) Mechanism / evidence.** 610 introduces a third required firmware file and maps it into GSP boot
args: `arch/nvalloc/common/inc/nv-firmware.h:36,106` (`NV_FIRMWARE_TYPE_UCODES` →
`ucodes_ga10x`), `arch/nvalloc/unix/src/osinit.c:1919-1923` (610) / `:1930-1933` (615) loads it and
fails firmware load if absent; `src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c:5895-5899` (610) /
`:6576-6582` (615) builds a radix3 over the raw file, and `:5548-5551` / `:6229-6232` pass
`bindataArgs.radix3/size` to GSP-RM (`gsp_init_args.h:98-102`). 595 and 580 have no UCODES type,
no pUcodesBin, and their `.run` firmware dirs have only gsp_*.bin; 615 ships a **58,215,936-byte**
`ucodes_ga10x.bin` and 620 a 56,128,512-byte one (both mandatory).
- File header is `NVUCODES` magic/version=1/numEntries=0x50d/fingerprint
  (`src/nvidia/src/kernel/core/bin_data_pvt.h:85-113`). Triage of the 615 file: mostly high entropy
  (likely encrypted/signed bindata), but at least one plaintext RISC-V image exists around
  0x1592a60 with display/LUT strings ("Start LUT calculation", "brightness update failed from DIP"),
  i.e. at least some ucode is not encrypted at rest.
- 615 also adds magic/size/flags to `GSP_ARGUMENTS_CACHED` (`gsp_init_args.h:60-71`,
  `kernel_gsp.c:6153-6154`) and `vbiosOverrideArgs` (:107-108). Those are GSP-RM (PL2) inputs; only
  the ucodes blob is a candidate for code execution on a secure/engine processor.

**2) Why not covered.** New in 610; prior work only looked inside `gsp_ga10x.bin` and the FMC
container, not this separate mandatory host firmware file.

**3) Bench experiment.** On 610/615 (ucodes required): replace via 9p with a same-size mutated copy.
(a) All-0xFF: if boot continues, some regions are unauthenticated; if it fails, note which error.
(b) Mutate only the plaintext RISC-V image at 0x1592a60: if the engine consuming it is display/DIP,
expect display/backlight symptoms; if it is loaded by GSP into a secure falcon, expect FMC/GSP error.
(c) Mutate encrypted regions and compare error codes to distinguish signature vs decryption failure.
Check PBUS FMC error and GSP logs for partition/engine IDs.

**4) Cost / risk.** Medium: 610/615 stack + 58 MB file handling over 9p. Risk: boot failure only.

**5) Falsification.** Any mutation fails signature/auth before execution; the plaintext image is
display-only; no ucode is consumed by SEC2/PMU/FMC. Then this is a PL1/display surface, not PL3.

---

## C5. 615 `RmGspPagingConfig`: demand paging of GSP-RM code/data/stack/WPR heap

**1) Mechanism / evidence.** 615-only registry `RmGspPagingConfig` (bits: INIT_CODE, RM_CODE,
INIT_DATA, RM_DATA, INIT_STACK, RM_STACK, INTR_STACK, WPR_HEAP; `interface/nvrm_registry.h:2875-2905`)
is read at `gsp/kernel_gsp.c:4729-4757`, gated by `bImemPagingSupported` (GB202/GB203/GB205/GB206/
GB207/GB20B/GB20C/GR100/GR102 true; `generated/g_kernel_gsp_nvoc.c:488-500`), and written into
`GspFwWprMeta.pagingConfig` (`gsp_fw_wpr_meta.h:195`; setter `kernel_gsp_gh100.c:459`). Comments say
RM stack paging skips the DMEM stack reservation and WPR_HEAP paging "donates unused ucodes from
bindata to malloc". This changes which GSP-RM pages are resident and where stacks/heap live, i.e. a
post-auth code/data placement mode. It is PL2 (GSP-RM), not FMC; only indirect value for PL3.

**2) Why not covered.** New in 615; notes do not mention pagingConfig.

**3) Experiment.** 615 stack: `NVreg_RegistryDwords="RmGspPagingConfig=0xFF"` (then per-bit 0x01,
0x02, 0x80); confirm the driver warning prints the enabled bits, boot, compare WPR2 regs/LTR/GSP
logs. If it boots, check whether paged source is ever host-reachable (GSP DMA to WPR heap is not a
host mapping; sysmem heap only on zero-FB). Try a GSP DMA write to the paging pool during suspend
(prior memmgrMemWrite primitive) to see if code pages can be modified post-auth.

**4) Cost / risk.** Low once 615 stack; boot-failure risk only.

**5) Falsification.** GB202 rejects the config, or all bits are ignored; no host-accessible page
source; paging only moves pages within WPR.

---

## C6. New FMC behavior flags: ICU auth, CBC-SR scrub, 620 flags/TDISP

**1) Mechanism / evidence.** 615 adds `bIcuEnabled` (set from
`PDB_PROP_GPU_ICU_COMPONENT_SUPPORTED`, GR100/GR102 only; `kern_gsp_gh100.c:547`) and
`bScrubCbcSr` (`gpuRequiresCbcSrScrub_HAL`, GB20B/GB20C/GR100/GR102 only; default false on GB202;
`arch/blackwell/kern_gpu_gb20b.c:497-523`, dispatch `generated/g_gpu_nvoc.c:2148-2160`). 620 adds a
32-bit `flags` (`SEC2_UCODE_SIDE_LOAD` bit0) and `gspTdispParams.bTdispEnabled` (`gspifpub.h:60,91,
134,143-144,162`); the side-load property is hardcoded false (`generated/g_gpu_nvoc.c:202`), TDISP is
Rubin-only (`tdisp/arch/rubin/tdispmgr_gr100.c`). These are host-controlled booleans in the PL3 boot
struct, never exercised on GB202.

**2) Why not covered.** 615/620 additions; prior matrix tested WprMeta/desc fields, not these.

**3) Experiment.** 615/620 harness sets `bIcuEnabled=1`, `bScrubCbcSr=1`, `flags=1`,
`bTdispEnabled=1` individually; observe FMC error class/timing, WPR2 regs, LTR. Look for a mode that
skips a scrub/auth step or changes WPR layout. 615 only for ICU/scrub; 620 for flags/TDISP.

**4) Cost / risk.** Low; boot-failure risk.

**5) Falsification.** FMC ignores the fields (identical boot) or rejects immediately with an
unrelated error; no WPR/layout delta.

---

## C7. 620 BMSAI / BAR1 exception (newer than requested; include as optional)

**1) Mechanism / evidence.** 620 adds BMSAI bits in the same host-writable scratch register
(`dev_pmc_zb_addendum.h:40-45`: BMSAI_MODE_ENABLED bit7, BMSAI_MODE_CAPABLE bit8),
`gpuIsBmsaiEnabledInHw_GB100` / capable (`kern_gpu_gb100.c:1218-1239`), ConfCompute properties
(`conf_compute.c:119-143`, regkey path requires ARMv9A Grace at :300-312), and BMSAI BAR policy:
without `RmBmsaiAllowRdma=1` BAR1 is disabled (`bus/kern_bus.c:240-243`,
`bus/arch/maxwell/kern_bus_gm107.c:405-435`); with it BAR1 is initialized ("Initializing BAR1 under
BMSAI"). Teardown rebinds BAR1/2 to an invalid instance block because "BMSAI runs with the MMU CC
checks disabled" (`bus/arch/hopper/kern_bus_gh100.c:70-80,199-205,762-780`). Forcing CC+BMSAI scratch
bits on a non-BMSAI card creates a driver-vs-firmware mismatch; `RmBmsaiAllowRdma` is the only
supported way to get a BAR1 window under BMSAI.
- `RmCCUnprotectedVidmemSizeInMB` (`mem_mgr.c:200`) only applies in protected-PCIe mode.

**2) Why not covered.** 620-only; notes have no BMSAI/BAR1-RDMA test. BMSAI is designed to *reduce*
host vidmem access, so this is a mismatch/BAR-window long shot, not a likely bypass.

**3) Experiment.** 620 stack: BAR0 0x590 = bit0|bit7 (±bit8), registry `RmBmsaiAllowRdma=1`, open;
verify dmesg "Baremetal Secure AI is enabled by HW", BAR1 resource size/mapping, and PRAMIN/BAR1
reads of WPR2 pages (0x7a8f20000 etc. from prior boots). Compare with `RmBmsaiAllowRdma=0` (expected
BAR1 disabled) and with scratch bits cleared.

**4) Cost / risk.** High: 620 native stack; BMSAI paths may hang init.

**5) Falsification.** Scratch bits are overwritten by FSP/reset or driver logs non-BMSAI; BAR1 stays
VAS/zero or disabled; WPR2 still returns 0xbad0ac00.

---

## C8. Forced SRIOV / vGPU GSP plugin offload (595/615)

**1) Mechanism / evidence.** GB202 is `bSriovCapable` (`generated/g_gpu_nvoc.c:801-810`), so registry
`RMSetSriovMode=1` (`interface/nvrm_registry.h:2165-2167`; `gpu_registry.c:103-135`) can set
`bSriovEnabled` on bare metal, which sets `bVgpuGspPluginOffloadEnabled=true`
(`gpu_registry.c:128-135`). 615 adds `RmEnableVgpuGspSingleVmMode` (`kernel_gsp.c:4715-4718`,
`gsp_init_args`/WprMeta partition count) and GMCAPI vGPU plugin bootload with NVKV params including
`PLUGIN_HEAP_MEMORY_PHYS_ADDR/LENGTH`, guest FB segment PA/length lists, and log buffer offsets
(`interface/gmcapi/gmcapi_vgpu.h:1004-100E`; handlers in `kernel_hostvgpudeviceapi.c`). The plugin
task runs in GSP-RM (PL2); host supplies heap/guest segments. No new PL3 evidence, but it is a new
host-controlled partition/plugin path that prior notes only observed as "offload disabled bare metal".

**2) Why not covered.** Notes say bare-metal `bVgpuGspPluginOffloadEnabled=false`; they did not try
forcing SRIOV mode or the 615 single-VM/plugin bootload path.

**3) Experiment.** 610/615: `NVreg_RegistryDwords="RMSetSriovMode=1"` (and single-VM key), boot,
check dmesg/partition count and whether GMCAPI VGPU bootload is accepted; if a plugin task starts,
supply host heap/segments and inspect plugin logs/behavior. Expected: driver may refuse without
hypervisor/VF context; if it boots, PL2 plugin surface.

**4) Cost / risk.** High (SRIOV/VF plumbing); medium risk of GSP init failure.

**5) Falsification.** `bSriovEnabled` rejected/ignored without hypervisor; plugin task not booted;
no secure-partition side effects.

---

## Negatives / refactors (do not spend bench time)

- **inst-in-sys**: field never set in 595/610/615 (`gspifpub.h:78`; no assignment in
  `kernel_gsp_gh100.c`; `gpuIsGspToBootInInstInSysMode_GB202` returns false,
  `kern_gpu_gb202.c:344-360`); the InstInSys FMC archives are not present/declared in the open tree;
  coordinator's native-595 run with `=1` booted identically and WPR2 regs matched. Falsified.
- **NVLink encryption qual mode**: new 610/615 (registry `RmNvlinkEncryption...QUAL_MODE`,
  `kernel_nvlinkoverrides.c:355-357`; selects SPDM/CC FMC), but only in the **monolithic-RM
  (non-GSP-client)** branch of `kfspGetGspUcodeArchive` (`kern_fsp_gh100.c:850-935`). Our GSP-client
  path uses the earlier branch (:826-844), so qual mode does not select the FMC image here.
  Single-GPU qual mode is allowed (`kernel_nvlink.c:4335`) but not applicable.
- **HS-binary 0x1027**: 580 lacks it; 595/610/615 have the same GMCAPI/RPC loader
  (`kernel_gsp_falcon_ga102.c:311`, `kernel_gsp.c:549-553`); 615 only adds a GMCAPI wrapper. No new
  host trigger or verification change. Prior C44 remains as-is.
- **GR context patch**: 610 adds FB-only allocation constraints (`kernel_graphics_context.c`),
  615 adds lock/param-size checks; no new patch buffer or host-controlled pointer. Prior C11 unchanged.
- **CrashCat/CPER/op_event/OOB/events**: 610/615 add CPER records, op_event logs, NSM OOB logging,
  event bus, crashcat v1; host-visible logging/telemetry, no code exec. OOB is send-only and gated by
  a PLM register; disabled in CC (620 also BMSAI).
- **libos/GSP log copy**: 595 adds `RmGspPreserveUnloadLogs` and per-task GSP log-buffer-size keys,
  615 adds the FSP DMEM dump (C3); these are host-readable log paths, no code exec. C3 is the only
  log path with plausible FMC/FSP data exposure.
- **Firmware update / FMC container**: 615 refactors container section parsing (`.fwimage/
  .fwsignature/.fwversion/.fwucodes`, `kernel_gsp.c:6470-6600`) and merges GB202 prod/debug containers
  (prior-art #4); no new update path, no key that skips COT/hash/signature. Resume still re-validates
  the COT hash (0x377, prior result).
- **GC6**: no new reparse/per-cycle boot path; `bScrubCbcSr` is GB20B/GR100-only on GB202.
- **PMU/SEC2**: only PMU reserved-memory offset refactor (`kern_pmu.c:81-170`) and SEC2 side-load flag
  hardcoded false; no new host ucode load or DMEM primitive found.
- **SPDM/keystore (615)**: keystore and key derivation refactors are CC-only; SPDM heartbeat/command
  text changes are formatting (620 adds a force-disable liveness key, not boot auth).
- **Registry keys**: no new key disables COT/FMC hash/signature or WPR verification. New keys are
  logging/health (`RmGspPreserveUnloadLogs`, `RmGspStallDetection`, `RmGspPeriodicHealthcheck`,
  `RmGspGpuContainmentCheck`, `RMGspStateMonitor`, log buffer sizes), CC/NVLink modes
  (`RmConfidentialCompute` incl. BMSAI, `RmNvlinkEncryption*`, `RmCCUnprotectedVidmemSizeInMB`),
  placement/paging (`RmGspPagingConfig`, `RmInstLoc*`), debugger (`EnableDebuggerInterface`, 610,
  unused in open source), SRIOV/vGPU (`RMSetSriovMode`, `RmEnableVgpuGspSingleVmMode`), TDISP
  (Rubin-only), and BMSAI (`RmConfComputeForceBmsaiCapable` only *reports* capability; enabling needs
  the scratch bit or a Grace CPU regkey).
- **GSP init args (PL2)**: 610 adds `bindataArgs`; 615 adds magic/size/flags/`vbiosOverrideArgs`
  (`gsp_init_args.h:60-108`, `kernel_gsp.c:6153-6154`). These are a similar size/magic trust boundary
  but for GSP-RM (PL2), not PL3; note for a future PL2 push, not this task.

## Version map (security-relevant first appearance)

- 580: PMC scratch CC/DEV/NVLE bits and CC driver path already present; CC FMC archive present.
- 595: `bInstInSysMode` field (dead); GSP queue-element/`rmStateMonitorBufferArgs` ABI; CC key
  rotation LCE10-17; GSP log/stall/timeout/state-monitor keys; FMC ABI otherwise similar.
- 610: external `ucodes_ga10x.bin` + `bindataArgs` (PL2); CPER/op-event; NVLink qual-mode key;
  `EnableDebuggerInterface`; FMC ABI still no magic/size.
- 615: FMC boot-params magic/size + ICU/CBC-SR flags; `RmGspPagingConfig`; FSP DMEM log command;
  GSP init-args magic/size/flags + VBIOS override; vGPU single-VM mode; merged GB202 FMC containers.
- 620: BMSAI implementation/scratch bits/BAR1-RDMA exception; FMC `flags`/SEC2 side-load (hardcoded
  false)/TDISP bool (Rubin); `RmCCUnprotectedVidmemSizeInMB`; SPDM heartbeat force-disable.

## Source roots used

- `/root/research/gb202/agents/feature-delta/src610`, `.../src615` (working trees)
- `/root/research/gb202/src580p`, `/root/research/gb202/src595` (pristine)
- `/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08/firmware/ucodes_ga10x.bin`
- `/root/research/gb202/driver620/NVIDIA-Linux-x86_64-620.73.04/`
