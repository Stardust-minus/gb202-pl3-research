# Prior-art sweep for GB202 PL3 / privileged-register work (2026-12-03)

Read-only audit. No GPU, bench, or SSH access was used. Local prior art is the
`shuttie/bf16-unlock-blackwell-research` clone at
`/root/research/bf16` (HEAD `f8d70e2`, committed 2026-11-26; `git ls-remote`
confirms upstream has no newer commit). Public sources were checked for
material after that date, through 2026-12-03.

Status vocabulary: **DONE** (someone executed it and there is a result),
**PROPOSED/BACKLOG** (named in a plan or issue, not executed), **NOT FOUND**
(no public or local execution found). "Ours" means `/root/research/gb202`
notes/tests, cited separately and not treated as someone else's evidence.

## Status table

| # | Path | Status | Who / where | What they reached | Date |
|---|---|---|---|---|---|
| 1 | SMBPBI in-band proxy (FSP NVDM 0x18, REGISTER_ACCESS, PBI postbox) | **NOT FOUND** (framing only; premise weakened) | NVIDIA headers; OpenBMC/OpenUBMC; ours | Public framing documented; retail 5090 does not answer SMBPBI over SMBus; the open GPU driver treats NVDM 0x18 only as a response type; no relay evidence; our raw 0x18 probe got no answer | Mar 2026 (OpenUBMC), 2026-12 (headers), ours 2026-12-03 |
| 2 | FMC pre-auth parsing (ACR boot params, WprMeta, 615 ABI, radix3 fuzz, second signature buffer, TOCTOU) | **DONE (partial)** / several sub-items **NOT FOUND** | bf16 (`experiments/09`, `05`), ours, NVIDIA source docs | Full WprMeta matrix; signature section and record window; bootloader size/address rules; second signature buffer host-controlled (ours); container/radix3 TOCTOU hit but no execution-layer change (ours). ACR descSize only one value; descOffset/carveout/target/615 ABI/radix3 fuzz untested | bf16 2026-10/11; ours 2026-12-03/04 |
| 3 | Force CC mode on non-CC GB202 (0x590, CC FMC, SPDM, gspSpdmParams) | **NOT FOUND** (ours: partial probe) | Public driver source; ours; public consensus | Mechanism public in driver source; no public GeForce attempt. Ours selected CC FMC only and got FMC 0x8f without CC mode; scratch/regkeys/SPDM never set | 2026-12-03 (ours); public docs 2026 |
| 4 | Bare PCIe FLR and WPR2 residue | **NOT FOUND** (content read untried) | bf16 (`05.20`), NVIDIA forum/issues, ours | bf16 FLR'd with driver unbound, saw WPR2 reset, no content dump. Public 2026 reports WPR2 survives FLR after unclean GSP shutdown; nobody read its contents. Ours: normal/error-state WPR2 hard firewall; teardown wipe | bf16 2026-10/11; forum 2026-10-25/11-07; ours 2026-12-03 |
| 5 | Forced non-FSP BootROM/FMC boot (BCR, BooterLoad/Unload) | **NOT FOUND on Blackwell**; DONE on Turing/Ampere | bf16; phiraml/gpu-unlock-ada; Consensus-Protocol/cmp170hx; NVIDIA/nouveau | No GB20x Falcon booter ships; host-driven FMC bootstrap deadlocks; host BCR/PFALCON2 reads return 0xBADF5040. Turing/Ampere unbounded booter signature DMA and Ada copy-length bug are public, but no Blackwell port | 2026-10-25/28; 2026-06-07; 2026-10-26 |
| 6a | SR resume / CBC SR state | **DONE** (ours; bf16 surface only) | bf16 (`experiments/06`), ours, public 535 header | bf16: host cycle, ciphertext, radix3 plaintext; no tamper test. Ours: zero-page bit accepted, 40k-page smear consumed, ciphertext change 0xa8, internal zero 0xa6, key search negative. Public 535 header documents hmac/wprMetaHash/heapFreeListHash/dataHash | 2023 header; bf16 2026-10; ours 2026-12-03 |
| 6b | COT frtsSysmemSize / frtsVidmemOffset layout | frtsVidmem **DONE**; frtsSysmemSize **NOT FOUND** | bf16 (`05.04`-`05.10`), ours | Vidmem size exact 0x100000, offset 128K-aligned from FB end, >=1 GiB window; resume frtsV must be Keep-WPR size 0 (ours, 0x89). frtsSysmemSize never varied | bf16 2026-10/11; ours 2026-12-03 |
| 6c | WprMeta crash queue PA | **NOT FOUND** | Public source only | Host sets `sysmemAddrOfCrashReportQueue`/size in WprMeta; no one tested a host-chosen PA or GSP writes to it | header current |
| 6d | SEC2 DMEM write window | **DONE (negative)** | bf16 (`04.6`), ours | 24 ICD write opcodes returned ERROR[14] or aliased to RDM on a halted core; SEC2 reads zero/blocked; no write window | bf16 2026-10; ours 2026-12-03 |
| 6e | OOB / thermal surfaces | **NOT FOUND** (write) | bf16 (`specs/03`, `experiments/14`), public thermal tools | OOBHUB CMS2 indirect read is a repeating table; thermal sensors are read-only MMIO/NVAPI; no privileged write found | 2026 |
| 6f | GR context patch buffer | **PROPOSED/BACKLOG** | bf16 (`03.5`, IDEAS C11), ours (`pmu-engines` C5) | bf16 diffed 287 entries, 10 post-use value changes; no rewrite tested. Ours proposed edit/consume test, not run | bf16 2026-10/11; ours 2026-12-03 |
| 6g | 615 ucodes_ga10x.bin (NVUCODES) consumption | **PROPOSED/BACKLOG** | bf16 (`16.6`, `17.3`), public nova-core loader, ours | Inventory only (magic NVUCODES, v1, 0x50d entries, 18 descriptors); public loader passes blob to GSP-RM; no injection/consumption test | bf16 2026-10/11; public 2026-08; ours 2026-12-03 |
| 6h | bInstInSysMode execution-layer TOCTOU | **DONE (partial, ours)** | ours (`vm-lab` 541-562); public struct docs | =1 boots on 595 native; WPR2 registers unchanged; hash-after flip/execution following not tested | 2026-12-03 |
| 6i | 620 BMSAI forced mode | **NOT FOUND** | Public headers/NVML; ours (`feature-delta` C7) | Bits 7/8 public (`CC_BMSAI_MODE_ENABLED/CAPABLE`); no test anywhere | public current; ours 2026-12-03 |
| 7 | Other new/relevant findings | mixed | see section 7 | Public SRMeta hash layout; FLR/WPR2 reports; FSP register decoupler; SMBPBI negative; ABI matrices; no December PL3 progress | 2023-2026 |

## 1. SMBPBI in-band proxy (FSP NVDM 0x18)

**The bf16 repo has no SMBPBI work at all.** `grep -ri smbpbi` over
`/root/research/bf16` returns zero hits; its FSP section only covers COT, caps,
clock boost, and PRC (`/root/research/bf16/specs/01_boot-chain.md:344-388`).
So this path has no prior execution in the closest public repo.

**Public framing exists, but not an in-band host tool.**
`src/nvidia/arch/nvalloc/common/inc/oob/smbpbi.h` in
`NVIDIA/open-gpu-kernel-modules` defines the command word
`|I|C|R|STATUS|ARG2|ARG1|OPCODE|`, and the opcodes named in the task:
`GET_CAP_DWORD 0x01`, `SET_MASTER_CAPS 0x0a` (alias `SET_PRIMARY_CAPS`),
`REGISTER_ACCESS 0x11`, `ACCESS_WP_MODE 0x17` (0x5A disabled / 0xA5 enabled).
`REGISTER_ACCESS` uses Arg1 0=write/1=read and passes an address in ARG2; the
header's only named register indices are `SCRATCH_PAGE`, `EVENTS_PENDING`, and
`EVENT_MASK` (max index 2), but the generic constructor accepts an arbitrary
address and the header documents no address space, alignment, or whitelist. It
is therefore not established that this opcode is a general GPU-MMIO writer; the
"PMU-side register writer" premise is unproven.
Source (current): <https://raw.githubusercontent.com/NVIDIA/open-gpu-kernel-modules/main/src/nvidia/arch/nvalloc/common/inc/oob/smbpbi.h>.
Public tooling is BMC-side: OpenBMC `dbus-sensors` has an `SmbpbiSensor`,
NVIDIA maintains a downstream fork, and `MouchenHung-QUANTA/NVIDIA_ACCESS`
advertises "smbpbi/direct access". NVIDIA's SMBPBI design guide DG-06034-002 is
not public. No host-side SMBPBI-over-FSP tool or library surfaced.

**NVDM 0x18 is documented as a type, but on the GPU it is receive-only.**
`NVDM_TYPE_SMBPBI 0x18` is in `nvdm_format.h` and `fsp_nvdm_format.h`; the
transport comment says NVDM over MCTP/EMEM is "the communication mechanism used
between FSP management partition and CPU-RM/other uprocs", with RM on EMEM
channel 0 and PMU/SOE on channel 4 (1 KiB at offset 4096)
(<https://git.vgpu.io/open-iov.git/tree/userspace/sdks/nv525/nvalloc/common/inc/fsp/fsp_nvdm_format.h>).
Critically, the only GPU-side handling in the open source is in the response
dispatcher: `kern_fsp_gh100.c:485` and `kernel_sec2_gb20b.c:360` both do
`case NVDM_TYPE_SMBPBI:` next to `..._RESPONSE:` and call
`kfspProcessCommandResponse`/`ksec2ProcessCommandResponse`. There is no GPU-side
SMBPBI request builder; the send paths that exist are NVSwitch/SOE code
(`src/common/nvswitch/kernel/ls10/smbpbi_ls10.c`), not the GPU FSP/SEC2. Local
public-source copies: `/root/research/gb202/src580p/src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c`
and `/root/research/gb202/src580p/src/nvidia/src/kernel/gpu/sec2/arch/blackwell/kernel_sec2_gb20b.c`.
This is the best evidence that host-originated NVDM 0x18 is response-only in
practice, though a raw EMEM write could still be attempted.

**Retail 5090 evidence is negative at the SMBus level.** OpenUBMC community
testing (2026-03-30) concluded the RTX 5090 does not support reading
temperature, power, part number, serial, or firmware version through NVIDIA's
SMBus Post-Box protocol; only direct register reads worked, within 5 C of
`nvidia-smi` (<https://discuss.openubmc.cn/t/topic/5341>). The earlier thread
(2026-01-28 to 2026-02-04) reports the postbox status never returned 0x1f and
power queries got no response
(<https://discuss.openubmc.cn/t/topic/4471>). This is BMC-side SMBus, not FSP
NVDM, but it means no SMBPBI endpoint was found on the board SMBus; an FSP relay
would have to reach a PMU server that is not otherwise observable.

**No relay evidence.** The "visible by both the PMU and the driver sides"
comment on `NVDM_PAYLOAD_COMMAND_RESPONSE` shows the payload header is shared,
not that the FSP forwards host requests. No public code, issue, or write-up
shows a host SMBPBI request reaching the PMU.

**Ours.** A raw post-boot NVDM 0x18 probe got no answer
(`/root/research/gb202/fsp-rpc-notes.md:21-31`); the PCI-config PBI capability
at 0x9c has a writable mutex but never answers `GET_CAPABILITIES`, on a fresh
pre-driver card or under 615
(`/root/research/gb202/vm-lab.md:572-583`). We only ever used EMEM channel 0.
The one untried framing variant is NVDM 0x18 on EMEM channel 4 (PMU/SOE).

**Verdict: NOT FOUND, and the premise is weaker than our 5-15% estimate.**
Framing is public; execution, relay, and a host request path are not.

## 2. FMC pre-auth parsing

| Sub-item | Status | Evidence |
|---|---|---|
| WprMeta magic/rev/verified/fbSize/frtsSize/heap sizes | DONE (bf16) | `05.11`-`05.18`, `09.7`; `specs/01_boot-chain.md:169-197` |
| sizeOfBootloader / code / data / manifest offsets | DONE (bf16) | `09.1`, `09.8`, `05.23`; 4K alignment, 256 MiB `0x836`, manifest 0, code/data inert |
| Signature section slots, record size, mode, table | DONE (bf16) | `09.2`-`09.4`; slots 0/1 verified, 2/3 inert, record `[0x180,0x200]`, mode {1,2}, `0x880/0x884` auth-bound |
| sysmemAddrOfSignature / radix3 address | DONE (bf16) | `09.5`, `09.6`; signature 4-byte aligned + first-word marker; radix3 pinned |
| gspRmDescSize | DONE (one value, ours); window NOT FOUND | ours: 0x2000 -> FMC 0x1c on 580, 0x824 on 595 (`/root/research/gb202/vm-lab.md:386-398`, `541-562`); bf16 never varied it; public struct only |
| gspRmDescOffset page crossing | **NOT FOUND** | proposed in `/root/research/gb202/agents/sec-parsers.md:130-228`; no execution |
| wprCarveoutOffset/Size | **NOT FOUND**, and likely dead | bf16 calls them "not mapped" (`/root/research/bf16/specs/09_fmc-parsers.md:205-215`); NVIDIA nova-core says Blackwell FSP expects both zero and "obtains WPR info from other sources" (<https://lore.kernel.org/rust-for-linux/20260131005604.454172-12-jhubbard@nvidia.com/t/#u>) |
| target (DMA aperture) | **NOT FOUND** | proposed in sec-parsers C1; bf16 never varied |
| bInstInSysMode | DONE (ours, partial) | =1 boots on 595 native; WPR2 regs 0x1FA824/28/2C unchanged (`/root/research/gb202/vm-lab.md:541-562`); execution-layer TOCTOU untested |
| pmuReservedSize @0xF4 | **NOT FOUND** | public struct and value 0x1941000 in nova-core patches; bf16 matrix and ours never tested (`/root/research/gb202/vm-lab.md:612-622`) |
| 615+ FMC boot ABI: magic `'FMC '`, size, bIcuEnabled, bScrubCbcSr | **NOT FOUND** | public in `gspifpub.h` (`GSP_FMC_BOOT_PARAMS`, 256 bytes); public ABI matrix confirms 595->615 break; proposed in `/root/research/gb202/agents/sec-parsers.md:229-301`; 615 native stack exists but no harness |
| radix3 ELF / program-header structural fuzz | **NOT FOUND** | proposed in sec-parsers; bf16 only tested image bytes (`09.9`) and the radix3 address (`09.5`) |
| signature pointer into a second host buffer | DONE (ours) | `BF16_SIGBUF`: FMC parses at the new address, allocation size/segment position host-controlled, no extra bound (`/root/research/gb202/vm-lab.md:44-50`); bf16 calls it open (`09.6`, limits) |
| TOCTOU hash/decrypt vs use | DONE (ours, negative for execution) | FMC container race: flip after hash accepted, flips late in the window boot stock; radix3 hash bypass hit, but execution uses an earlier copy (`/root/research/gb202/vm-lab.md:52-109`, `111-143`); bf16 proposed C20 but did not run it |

**bf16's WprMeta matrix is the main prior execution.** The field map is in
`/root/research/bf16/specs/01_boot-chain.md:169-197` and the tests in
`/root/research/bf16/experiments/09_fmc-cold-boot-parsers.md` (09.1-09.9) and
`/root/research/bf16/experiments/05_fmc-fsp-boot-inputs.md` (05.11-05.18,
05.23). It explicitly does **not** map the ACR boot-parameter block:
`/root/research/bf16/specs/09_fmc-parsers.md:213` and
`/root/research/bf16/IDEAS.md:669-689` (C02, "unvaried boot fields",
PROPOSED/BACKLOG). `wpr_oracle.sh` fields 0-18 cover WprMeta only
(`/root/research/bf16/tools/driver-harness/wpr_oracle.sh:9-21`); the
instrumentation prints `bootGspRmParams.{gspRmDescOffset,gspRmDescSize,target,bIsGspRmBoot}`
but never varies them (`/root/research/bf16/tools/driver-harness/bf16_boot_instr.patch:94-127`).

**The 615 ABI is the best untested parser surface.** Public source:
`GSP_FMC_BOOT_PARAMS` grows to 256 bytes with magic `'FMC '` and a 16-bit size;
`GSP_ACR_BOOT_GSP_RM_PARAMS` adds `bIcuEnabled` and `bScrubCbcSr` at 615
(`bInstInSysMode` already exists in 595) and later `flags`/TDISP
(<https://raw.githubusercontent.com/NVIDIA/open-gpu-kernel-modules/main/src/nvidia/arch/nvalloc/common/inc/gsp/gspifpub.h>).
The public ABI matrix (2026-11-28) says 595.58.03 and 595.91.07 are identical,
the break is 615 (88 -> 256 bytes), `pagingConfig` reuses old padding without a
revision bump, and HAL masks change
(<https://github.com/vanillartwork/blackwell-unlock-research/issues/1>). No
hardware test is reported there or anywhere else.

**Ours adds one important negative and one important positive.** Negative:
`gspRmDescSize=0x2000` is refused (0x1c on 580, 0x824 on 595), `bIsGspRmBoot=0`
refused, radix3 address/size bound to authentication. Positive: the signature
pointer and a second buffer are genuinely host-controlled, and the FMC
container hash/decrypt ordering was raced without changing executed code. The
cross-version same-key experiment (595 FMC accepted by the FSP, then 0x841
against the 580 booter) is ours only
(`/root/research/gb202/vm-lab.md:506-527`).

## 3. Forcing CC mode on a non-CC retail GB202

**bf16: no CC work.** `grep -ri confidential` finds only the key-session
hypothesis (`IDEAS.md:436`, issue #1) and the ConcatenatedFMC note
(`experiments/07_plaintext-corpus.md:90`); there is no scratch 0x590, no
`RmConfidentialCompute`, no SPDM test.

**The mechanism is public in driver source.** `gpuIsCCEnabledInHw_GB100` reads
`NV_PMC_ZB_SCRATCH_RESET_2_CC` = `NV_PMC_ZB_SCRATCH_RESET_2(4)` = 0x590, marked
RW-4A; bits 0 (CC mode), 1 (CC dev), 2 (CC firewall), 6 (NVLE), and in current
main also 7/8 (`CC_BMSAI_MODE_ENABLED/CAPABLE`) are defined
(`src/common/inc/swref/published/blackwell/gb100/dev_pmc_zb_addendum.h`).
The driver then selects the CC FMC, enables SPDM, encrypts queues, and uses the
host-chosen `gspSpdmParams` (`target`, `payloadBufferOffset`,
`payloadBufferSize`); the SPDM partition boot gates on mailbox0 `0x59D3B007`.
`RmConfidentialCompute` and `RmConfComputeSpdmPolicy` are public registry
strings. None of this is a public experiment on a GeForce.

**Only public CC-adjacent activity.** open-gpu-kernel-modules issue #1442
(2026-10-12, comments 2026-11-05/07) says the reporter used "CC-related
research driver changes" and PRC knob writes 8 and 6, but reports no CC mode,
no SPDM session, and no PL3 result; the failure no longer reproduced on
615.78.08 (<https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1442>).
The nova-core FSP documentation lists confidential-computing mode as a PRC
knob example but documents only the read sub-command 0x0c and no CC object ID
(<https://docs.kernel.org/gpu/nova/core/fsp.html>).

**Public consensus is negative, but not experimental.** NVIDIA NVML documents
CC as "Hopper or newer fully supported devices" and returns NOT_SUPPORTED
otherwise; a consumer-attestation analysis says GB202 has "No SEC2, No Key
Fuse" and therefore no CC
(<https://github.com/SolidRegardless/gpu-health-monitor/blob/main/docs/security/gpu-attestation-analysis-consumer.md>).
That blanket "no SEC2" is imprecise: bf16 measured SEC2 hardware present but
empty on GB202 (`/root/research/bf16/specs/01_boot-chain.md:390-417`). Treat
the consensus as an argument, not a measurement. Press claims that firmware is
"formally verified in SPARK" (2026-10-27 wave) are derivative marketing, not
evidence.

**Ours.** Only the CC FMC archive was selected (`BF16FmcSel=2`); the FSP
accepted and ran it, then GSP boot failed with mailbox0 0x8f. The scratch
0x590, `RmConfidentialCompute`, `RmConfComputeSpdmPolicy`, `gspSpdmParams`, and
SPDM were never set (`/root/research/gb202/vm-lab.md:400-432`;
`/root/research/gb202/agents/feature-delta.md:112-175`). The 0x8f result is
therefore **not** a falsification of CC forcing.

**Verdict: NOT FOUND / untried.** Public consensus says it should fail; no one
has measured it.

## 4. Bare PCIe FLR and WPR2 residue

**bf16 did the FLR but not the residue read.** With `41:00.0` unbound and FLR'd,
SS0/SS1/0x823808/READOUT_1 persisted, `FEAT_OVR_PLM` went to `0x80842bcf` and
was re-locked on rebind, "WPR2 reset and the GSP became inaccessible"
(`/root/research/bf16/experiments/05_fmc-fsp-boot-inputs.md:1026-1095`). It did
not dump pre-FLR WPR2 contents; its WPR host-read work returns the 0xbad0ac00
fill (`/root/research/bf16/experiments/05_fmc-fsp-boot-inputs.md:1396-1455`).

**Public 2026 evidence says WPR2 can survive FLR after an unclean shutdown.**
NVIDIA forum thread 386790 (2026-10-25; comments 2026-11-05/07) reports an RTX
PRO 6000 Blackwell Max-Q (`10de:2bb4`, same GB202 die) where FLR timed out after
QEMU teardown, config space read `ffffffff`, and only a cold BMC power cycle
recovered. The thread's model: WPR2 is torn down only by firmware after the GSP
unload message; the open module has no GB20x Booter-unload/FWSEC-SB path, so
after FLR the device waits for an FSP boot that never completes with WPR2 still
up. A bhyve/GB203 report in the same thread gives the explicit guest message
"unexpected WPR2 already up, cannot proceed with booting GSP" and says WPR2
survives FLR. **No one in the thread reads WPR2 contents**
(<https://forums.developer.nvidia.com/t/rtx-pro-6000-blackwell-max-q-10de-2bb4-flr-fails-on-vfio-pci-release-after-kvm-guest-shutdown-gpu-inaccessible-until-cold-power-cycle/386790>).
Issue #1442 reports a stale WPR2 that outlived a power cycle; issue #1080
reports WPR2 active after a GSP heartbeat timeout, with recovery needing a
secondary bus reset (<https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1080>, updated 2026-11-21).
Separately, NVIDIA's nova-core unload series (2026) implements an orderly
teardown that sends `UNLOADING_GUEST_DRIVER` and runs the Booter
Unloader/FWSEC-SB to reset WPR2, which is the firmware path the forum says the
proprietary open module lacks for GB20x
(<https://lwn.net/Articles/1069225/>).

**The reset timing is public.** The VFIO RFC of 2026-11-14 polls PCI config
0x2b8 bit 24 (BAR firewall) and BAR0 0xad00bc (FSP ready, 0xff) with a 5 s
timeout; it was moved to QEMU after review
(<https://lists.openwall.net/linux-kernel/2026/11/14/258>). This is the
precondition for any race, not a residue read.

**Suspend/GC6 windows.** bf16 proposed a GC6 re-run/bank-persistence test
(`IDEAS.md:379-404`, C35) but did not run it; ours exercised suspend/resume
heavily but never GC6. No public GC6 re-decrypt or WPR2 residue work was found.

**Ours.** In the normal and failed-boot states WPR2 is a hard host firewall:
post-boot PRAMIN reads return 0xbad0ac00 and writes do not land; after a failed
FMC boot the region is unlocked but wiped to 0xdeaddead; high-frequency
monitoring found no "image loaded but not armed" window
(`/root/research/gb202/vm-lab.md:177-205`, `475-494`). We never did a bare FLR
and read pre-FLR contents; it remains on our open list
(`/root/research/gb202/vm-lab.md:624-654`).

**Verdict: NOT FOUND (untried).** The public reports make a stale-WPR2-after-FLR
state plausible, but the card often wedges and nobody has looked inside.

## 5. Forced non-FSP BootROM/FMC boot on GB202

**No GB20x Falcon booter exists in any examined package.** bf16: no FSP or
BootROM image ships, no GB20x SEC2 booter, and the host-driven FMC bootstrap
(`RmDisableCotCmd=0x10`) deadlocks by design because it must reset a GSP whose
reset PLM is set by running GSP firmware
(`/root/research/bf16/specs/01_boot-chain.md:390-417`;
`/root/research/bf16/experiments/07_plaintext-corpus.md:150-209`;
`/root/research/bf16/experiments/02_registry-and-static-audit.md:141-224`).
phiraml/gpu-unlock-blackwell issue #1 (2026-10-25/27) extracted 86 unpublished
images from the Linux 610.43.03 closed module and 81 from Windows 610.88, but
every booter-sized candidate matched a known GA102/AD102 image; the conclusion
is "no Blackwell Falcon booter to port" and "a GB20x booter plaintext is
enough", with nothing touching a GPU
(<https://github.com/phiraml/gpu-unlock-blackwell/issues/1>).
gpu-unlock-ada issue #12 (2026-10-25 to 2026-11-28) independently reports the
same, adds that the GB202 debug and production FMC images are byte-identical
(signature/key only), and that the open-module `BooterLoadUcode` dispatch is a
NULL stub (<https://github.com/JustAResearcher/gpu-unlock-ada/issues/12>).
NVIDIA's June 2026 nova-core patch states FSP chipsets never load the SEC2
booter and drops the `booter_load`/`booter_unload` firmware declarations
(<https://lists.openwall.net/linux-kernel/2026/06/07/604>).

**The host cannot program the BCR on GB202.** A nouveau-list report
(2026-10-26) on a retail 5090 with 615.78.08 shows PFSP queue/msgq head/tail
and PFALCON EMEMC/EMEMD read live, while HWCFG1/2, CPUCTL, MAILBOX0/1,
IMEMC/DMEMC, FALCON_ENGINE, and the whole PFALCON2 block (MOD_SEL 0x8f3180,
RISCV_CPUCTL 0x8f3388, CORE_SWITCH_RISCV_STATUS 0x8f3240, BCR_CTRL 0x8f3668)
always return 0xBADF5040, decoded as PRIV_VIOLATION
(<https://lists.freedesktop.org/hyperkitty/list/nouveau@lists.freedesktop.org/thread/XBGRKK5PKPTNCHGT3ZRKTGDJEDLZFTQT/?sort=date>).
This directly undercuts any "host sets BCR DMAADDR/offset/target" plan from
PL0; the FSP's EMEM/queue is the only live host window.

**The older exploit class is public but not ported.** Turing's
`booterVerifyLsSignatures_TU10X` copies `WprMeta.sizeOfSignature` into DMEM
0x800 with no bound, giving a ROP chain over the signed booter; Ada's load
booter copies a host-supplied signature-blob length into a 0x40-byte stack
buffer with no clamp, canary checked after the copy
(<https://github.com/Consensus-Protocol/cmp170hx/wiki/Unlock-ROP-Chain>;
bf16 issue #3, 2026-11-13,
<https://github.com/shuttie/bf16-unlock-blackwell-research/issues/3>). On GB202
`sizeOfSignature=0x100000` still boots, so the Ada field class does not
transfer directly (`/root/research/bf16/specs/01_boot-chain.md:186`).

**Verdict: NOT FOUND on Blackwell.** Turing/Ampere/Ada prior art is DONE
publicly; there is no Blackwell port, no booter plaintext, and the host BCR
path is gated.

## 6. Other recorded surfaces

### 6a. SR resume round-trip / CBC SR state

bf16 ran the stock cycle, a bad SRMeta magic (hang), dumped 205.875 MiB of
high-entropy state, and parsed the plaintext radix3; it did **not** modify the
state or test integrity (`/root/research/bf16/experiments/06_sr-resume.md:1-46`;
`/root/research/bf16/specs/01_boot-chain.md:224-287`). The re-sent COT
verification was untested there.

Ours did the tamper matrix: a zero-page bit flip is accepted and resumes; a
40,000-page smear is consumed and returns 0x55; any ciphertext change in live
data fails 0xa8 at about 104 ms; zeroing any 32-byte internal segment fails
0xa6 before the state is touched; XTS/CBC/stream key and mode searches were
negative (`/root/research/gb202/vm-lab.md:145-160`, `209-303`).

**Public documentation corrects the model.** The 535-era nouveau header
defines the 128-byte block that current RM hides as `internal[32]` as four
32-byte fields: `hmac[32]` over the whole SRMeta with the hmac zeroed,
`wprMetaHash[32]` over WprMeta, `heapFreeListHash[32]` (zeros = no free list),
and `dataHash[32]` over WPR2 data "skipping over free heap chunks"
(<https://cregit.linuxsources.org/code/6.8/drivers/gpu/drm/nouveau/include/nvrm/535.113.01/nvidia/arch/nvalloc/common/inc/gsp/gsp_fw_sr_meta.h.html>;
introduced in the 535.54.04 nouveau series, 2023-09,
<https://lore.kernel.org/nouveau/20230918202149.4343-30-skeggsb@gmail.com/>).
Current `gsp_fw_sr_meta.h` keeps the same 256-byte layout but makes the block
opaque (`/root/research/gb202/src580p/src/nvidia/arch/nvalloc/common/inc/gsp/gsp_fw_sr_meta.h:29-72`).
This is the best public explanation for our 0xa6/0xa8 codes: the HMAC covers
the descriptor, and dataHash covers live WPR2 data while skipping free heap
chunks, which is why zero pages are writable. The 615 ABI matrix says
`GspFwHeapFreeList` is removed at 615, so the exact 615 semantics need
re-checking (`https://github.com/vanillartwork/blackwell-unlock-research/issues/1`).
No public source gives the HMAC key or a public tamper test.

**Verdict: DONE (ours), negative for code execution; public docs refine it.**
Our recorded "no integrity check" needs to be replaced by "integrity over live
state only; free heap chunks are skipped".

### 6b. COT frtsSysmemSize / frtsVidmemOffset

bf16 varied `frtsVidmemSize` (exactly 0x100000; 0x80000/0x200000 -> 0xd9) and
the vidmem offset (128K-aligned from FB end; 1 GiB window; one-byte misalign
-> 0xd6), and mapped the whole WPR layout lever
(`/root/research/bf16/experiments/05_fmc-fsp-boot-inputs.md:246-584`;
`specs/01_boot-chain.md:113-153`). It did **not** vary `frtsSysmemSize`; its
instrumentation prints the field only. Ours showed the resume COT's
`frtsVidmemSize` must be 0 (Keep-WPR), else the FMC returns 0x89; the offset is
ignored when size is 0 (`/root/research/gb202/vm-lab.md:496-504`). Public
nova-core sets `frts_sysmem_size: 0` and has a 2026-07 fix for the vidmem
offset calculation. **frtsSysmemSize remains NOT FOUND.**

### 6c. WprMeta crash queue PA

The public header documents the union that aliases the partition RPC fields:
`sysmemAddrOfCrashReportQueue` and `sizeOfCrashReportQueue`, with a comment
that CrashCat uses the same bytes as `elfCode/Data(Offset|Size)`
(`/root/research/gb202/agents/feature-delta/src615/src/nvidia/arch/nvalloc/common/inc/gsp/gsp_fw_wpr_meta.h:168-185`).
The host driver sets both from `pCrashCatQueueMemDesc`
(`/root/research/gb202/src580p/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:370-371`).
No one has tested a host-chosen PA or whether GSP/FMC writes to it. **NOT FOUND.**

### 6d. SEC2 DMEM write window

bf16 tested 24 ICD write candidates on a halted core; all returned ERROR[14]
or aliased to RDM, and it concluded the ICD aperture is read-only
(`/root/research/bf16/experiments/04_hs-sec2-fsp-memory.md:554-622`). Ours found
SEC2 DMEM reads poison the FSP during the COT window but found no write window
(`/root/research/gb202/vm-lab.md:195-204`). **DONE (negative).**

### 6e. OOB / thermal surfaces

bf16's only OOB result is an OOBHUB CMS2 indirect read with a repeating
128-dword block (`/root/research/bf16/specs/03_register-map.md:690`); the
thermal path on Blackwell runs through the GSP
(`/root/research/bf16/experiments/14_engine-map-census.md:300`). Public
Blackwell hotspot work is read-only MMIO/NVAPI (`BAR0+0xAD0A90`, six sensors;
CoolerControl commit `fc05dca0`, 2026). No privileged write surface.
**NOT FOUND (write).**

### 6f. GR context patch buffer

bf16 dumped the 287-entry `{address,value}` patch buffer at init and free; 10
values change, no address changes, and it calls them global-buffer overrides
(`/root/research/bf16/experiments/03_fecs-and-gr-context.md:448-507`). The
rewrite/consume test is card C11 in `/root/research/bf16/IDEAS.md:502-514`,
never run; ours repeats the proposal in
`/root/research/gb202/agents/pmu-engines.md:436-492`. **PROPOSED/BACKLOG.**

### 6g. 615 ucodes_ga10x.bin (NVUCODES) consumption

bf16 inventoried the 615 container: `NVUCODES` magic, version 1, count 0x50d,
18 falcon descriptors, and the separate `ucodes_ga10x.bin`
(`/root/research/bf16/experiments/16_crypto-model-compare.md:398-454`;
`17_cross-version-corpus-diff.md:173-290`). Public nova-core patches add an
optional ucodes loader: a TLV file names a payload, the image is mapped through
radix3 for GSP-RM, and Open RM requires it on all families except GB10Y
(2026-08-22, <https://lists.openwall.net/linux-kernel/2026/08/22/79>). Nobody
has injected or consumed a modified blob; ours proposed it in
`/root/research/gb202/agents/pmu-engines.md:170-233`. **PROPOSED/BACKLOG.**

### 6h. bInstInSysMode execution-layer TOCTOU

Ours set it to 1 on the native 595 stack: boot is clean and the WPR2 registers
are unchanged; the "hash after flip, execution follows" test was not run
(`/root/research/gb202/vm-lab.md:541-562`). Public source documents the field
and leaves it 0. **DONE partial (ours), execution-layer test NOT FOUND.**

### 6i. 620 BMSAI forced mode

Current main defines `CC_BMSAI_MODE_ENABLED` bit 7 and
`CC_BMSAI_MODE_CAPABLE` bit 8 in
`dev_pmc_zb_addendum.h`; NVML documents `NVML_CC_SYSTEM_FEATURE_BMSAI_ENABLED`
and `NVML_CC_SYSTEM_GPUS_CC_BMSAI_CAPABLE` ("Bare Metal Secure AI"). No public
or local test sets the bits. Ours proposed a BMSAI/flags/TDISP test in
`/root/research/gb202/agents/feature-delta.md` (C7). **NOT FOUND.**

## 7. Other genuinely new / relevant findings

1. **Public SRMeta hash layout (535-era, still current in size).** The 128-byte
   opaque `internal[32]` was once four named hashes in the same position
   (`hmac`, `wprMetaHash`, `heapFreeListHash`, `dataHash`). This is not new
   publicly (2023) but appears absent from our model and from bf16; it is the
   most decision-relevant find of this sweep. See 6a.
2. **NVIDIA's own nova-core documentation of the Blackwell boot ABI (2026).**
   `GSP_FMC_BOOT_PARAMS` magic/size, `GSP_ACR_BOOT_GSP_RM_PARAMS` fields,
   `pmuReservedSize`, `bScrubCbcSr`, and the remark that Blackwell FSP expects
   `wprCarveoutOffset/Size = 0`. Public structural detail, no exploit. Useful
   for narrowing the parser fuzz and for killing the carveout lever.
3. **FLR/WPR2 failure mode is now public and dated.** Forum 386790
   (2026-10-25 to 11-07) plus issues #1442/#1080 establish that WPR2 can
   survive FLR after unclean GSP shutdown and that the open module lacks the
   GB20x Booter-unload/FWSEC-SB teardown. No content read. This is a real
   untried window, with the caveat that the card often wedges.
4. **FSP register decoupler measured on retail GB202 (2026-10-26).** The
   nouveau-list report shows PFALCON2/BCR/IMEM/DMEM gated with 0xBADF5040 while
   EMEM/queue are live. This kills host BCR programming and confirms EMEM as
   the only host FSP surface.
5. **SMBPBI on retail 5090 is negative at the SMBus level (2026-03-30).**
   OpenUBMC testing could not obtain temperature, power, part number, serial,
   or firmware version through the SMBus Post-Box protocol; the earlier
   power/status query never returned 0x1f. Combined with the response-only handling in the
   GPU driver, path 1 is weaker than assumed.
6. **The 595->615 boot-ABI break is mapped publicly (2026-11-28).**
   `GSP_FMC_BOOT_PARAMS` 88 -> 256 bytes, magic/size added, `pagingConfig`
   reuses padding without a revision bump. No hardware test; this is the best
   untested parser surface.
7. **Prod/debug FMC collapse is family- and version-gated (bf16 issue #4,
   2026-11-28).** 595 GB202 differs by 286,078 bytes; 615/620 GB202 is
   byte-identical with only signature/key changes; PKEY field length is 97 B in
   595 and 104 B from 615. No hardware test
   (<https://github.com/shuttie/bf16-unlock-blackwell-research/issues/4>).
8. **No GB20x booter, independently confirmed (2026-10-25/27 and 2026-10-25
   to 11-28).** phiraml and gpu-unlock-ada both conclude the missing input is a
   GB20x booter plaintext or an FSP/FMC bug; neither exists publicly.
9. **VF PRIV is fused off on consumer GB202 (undated, ~2026).**
   `bird/vgpu-unlock-blackwell` got the vGPU RPC pipeline working for about 4 s,
   then the GSP crashed with Xid 119 on `NV_PPRIV 0x111424` returning
   0xbadf1002. This is another consumer-silicon hard gate, not a PL3 path
   (<https://github.com/bird/vgpu-unlock-blackwell>).
10. **Recent clean-room driver work (Nov-Dec 2026) is level-0 only.**
    QuixiAI/nvdriver issue #379 (2026-12-03) reports an RTX 5050 GB207 first
    open passing on 620.73.04; #37 (2026-12-01) deals with hard-coded WPR2
    sizes. No PL3/CC/SMBPBI work. Potentially useful as an instrumentation
    vehicle, not a result.
11. **No December 2026 PL3 progress.** The bf16 repo is unchanged since
    2026-11-26; its five issues were last touched on 2026-11-28 (issue #3
    corrections, new #4/#5); NVIDIA issues #1442/#1080 have no December
    updates. No public
    claim of a FEAT_OVR_PLM write on a retail 5090 was found. The press wave of
    2026-10-27 ("RTX 50 unlock dead", "SPARK formally verified") is derivative
    and should not be treated as measurement.

## 真正空白 (genuinely untried)

- **615 FMC boot ABI**: runtime sweep of magic/size (0, 1, 0xF8, 0x100, 0x108,
  0x200, 0x1000, 0xFFFF), `bIcuEnabled`, `bScrubCbcSr`, and the `pagingConfig`
  padding alias; no one has booted a 615 FMC with a mutated 256-byte boot-param
  block.
- **ACR boot params other than size**: `gspRmDescOffset` page crossing,
  `target` (0/1/2), `pmuReservedSize` at 0xF4, and a descSize window around
  stock. `wprCarveoutOffset/Size` are likely dead on the FSP path per NVIDIA's
  own nova-core comment, but untested on hardware.
- **Radix3 ELF / program-header structural fuzzing** (e_shoff, phdr counts,
  segment sizes) before the 0xaff check.
- **A fully independent second signature buffer** with a crafted section beyond
  the stock 4 KiB allocation; ours only shifted within/next to the stock
  allocation.
- **CC forcing**: scratch 0x590 (bits 0/1/2/6), `RmConfidentialCompute`,
  `RmConfComputeSpdmPolicy`, CC regkeys, SPDM partition boot magic
  `0x59D3B007`, and `gspSpdmParams` target/offset/size mutation.
- **Bare FLR WPR2 residue**: read pre-FLR WPR2 via PRAMIN before FSP re-init, or
  catch the stale-WPR2 state after an unclean guest kill; no public content
  read exists.
- **WprMeta crash queue PA** and **COT frtsSysmemSize**.
- **NVUCODES runtime consumption** (inject/modify `ucodes_ga10x.bin` and watch
  GSP-RM), **BMSAI forced mode** (bits 7/8), and **GR patch-buffer rewrite**.
- **SMBPBI on FSP EMEM channel 4** (PMU/SOE). This is the one untried framing
  variant, but the retail-card SMBPBI negative makes it low probability.
- **620 FMC `flags` / `SEC2_UCODE_SIDE_LOAD` / `gspTdispParams`.**

## 与我们的结论冲突 (conflicts with our recorded closures)

1. **"SR has no integrity check (confidentiality only)" is too strong.** The
   public 535-era `GspFwSRMeta` documents an HMAC over the descriptor plus
   `wprMetaHash`, `heapFreeListHash`, and `dataHash` over WPR2 live data
   (skipping free heap chunks). This explains both our 0xa6 (descriptor
   invalid) and 0xa8 (live data changed) and explains why a zero/free page bit
   was accepted. The zero-page success is not evidence of "no integrity"; it is
   evidence that free heap chunks are excluded. Any future SR plan must assume
   the HMAC key is required to re-sign.
2. **`wprCarveoutOffset/Size` is probably not a layout lever on the FSP path.**
   NVIDIA's nova-core code says Blackwell FSP expects both to be zero and
   obtains WPR info from other sources. Our C1 plan to sweep carveout values
   should be deprioritized or treated as a negative-control.
3. **Host BCR programming is contradicted.** The 2026-10-26 GB202 observation
   returns 0xBADF5040 (PRIV_VIOLATION) for the whole PFALCON2 block including
   `BCR_CTRL 0x8f3668`, `RISCV_CPUCTL`, and IMEM/DMEM. A "forced non-FSP
   BootROM via BCR" plan from PL0 is not supported by public evidence; the FSP
   EMEM/queue is the only live host window.
4. **SMBPBI availability is contradicted at the retail-card level.** OpenUBMC
   testing (2026-03-30) found no SMBPBI telemetry on a 5090, and the GPU driver
   has no SMBPBI request builder (response-only). Our own NVDM 0x18 probe got
   no answer. The path is not formally closed, but the premise that a PMU
   SMBPBI server is waiting to be proxied is unsupported.
5. **"CC on GeForce is possible" is contested by public analysis.** NVML
   documents CC as datacenter-only, and a consumer-attestation analysis says
   GB202 lacks SEC2/key fuses. That analysis is imprecise (bf16 measured SEC2
   present but empty), so this is an argument, not a measurement, but it is a
   real headwind our 3-5% estimate should absorb.
6. **WPR2-after-FLR is condition-dependent, not a single fact.** bf16 saw WPR2
   reset on an FLR with the driver unbound; the 2026 NVIDIA forum reports WPR2
   surviving an FLR after an unclean guest shutdown. Both can be true: a clean
   unload tears WPR2 down before FLR, an unclean one does not. Our "no load
   window" conclusion was measured in the driver-managed path and should not be
   generalized to the stale-FLR state.
7. **Public "no SEC2 / no key fuse" and "SPARK formally verified" claims are
   not measurement.** bf16 measured SEC2 hardware present but empty; the
   SPARK/formal-verification framing appears only in press summaries derived
   from one 2026-10-27 article. Do not use either as a hard closure.
