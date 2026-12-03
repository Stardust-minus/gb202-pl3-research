# GB202 secure-partition parsers: remaining novel paths

Date: 2026-12-04. Read-only local analysis. Bench actions are proposed, not executed
(the <bench-host> bench was off-limits for this task).

Sources read: `/root/research/gb202/vm-lab.md`,
`/root/.claude/projects/-root/memory/gb202-pl3-fmc-research.md`,
`/root/research/gb202/fsp-rpc-notes.md`, `/root/research/gb202/fwfile-harness-178.md`,
`/root/research/bf16/{experiments,specs,IDEAS.md}` (prior art),
pristine trees `/root/research/gb202/src580p` (580.173.02),
`/root/research/gb202/src595` (595.99.02), and shallow clones
`/root/research/gb202/agents/sec-parsers/src610` (610.43.03) and
`.../src615` (615.78.08). Local 595/615/620 driver packages:
`/root/research/gb202/driver595/extract`,
`/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08`,
`/root/research/gb202/driver620/NVIDIA-Linux-x86_64-620.73.04`.

The 595 native matrix just reported by the coordinator (descSize 0x2000 -> 0x824,
bIsGspRmBoot 0 -> 0x821, radix3 addr +0x1000 -> 0x83e, signature addr +0x1000 ->
0xa97, sizeOfRadix3Elf +0x1000 -> 0xaff, sizeOfSignature 0x100000 accepted) is
consistent with the 580 data and the prior art: **single-field WprMeta parsing is
mapped and is not weaker in 595**. That result is assumed true below and is not
re-proposed.

---

## 0. Bottom line

- The single-field parsers of COT, WprMeta, the bootloader image, the 0x1000
  signature block, and the radix3 pointer/size are closed. Re-running them with
  more values is not worth the bench time.
- What is genuinely unmapped is (i) the **ACR boot-parameter block** (not
  WprMeta) that the FMC parses *before* WprMeta, especially its host-controlled
  `gspRmDescSize` length and `wprCarveout*` fields; (ii) the **615-only ABI
  fields** (`magic`/`size`, `bIcuEnabled`, `bScrubCbcSr`, `pagingConfig`);
  (iii) the **plaintext radix3 ELF/manifest structure before authentication**
  (prior art only checked that the *encrypted* GspRmBoot manifest is not
  pre-auth parsed); (iv) the **COT sysmem-side FRTS size/pointer**, which prior
  art never varied (it varied only `frtsVidmemSize`).
- The direct BootROM bootstrap and the SEC2 "booter" routes are already closed
  by prior art (reset-PLM deadlock; no GB20x SEC2 booter image). The SEC2 COT
  mailbox path is real source code on GB20B but is dead with stock constants
  (384-byte RSA-3K signature/key vs the GB202 96/97-byte ECDSA bindata), so it
  is a patched-driver experiment with low expected value.
- No candidate here is high-probability. Every one is a lottery ticket whose
  first few boots mostly buy information (new codes, new ordering) rather than
  execution. The honest estimate for any of them producing PL3 within a focused
  week is in the single digits to low teens of percent.

---

## 1. Ground truth: closed, with sources

These are excluded from the candidate list; they are listed so the reader can
see which "obvious" ideas are already dead.

| Surface | Status | Evidence |
|---|---|---|
| COT hash, public key, container binding | anchored; 0x377 / 0x1db / 0x33 | prior art 05.16, 05.18, 05.19; `fwfile-harness-178.md` |
| COT version/size single-field mutations | done; validation inputs only | `fsp-rpc-notes.md` mutation matrix; prior art C13 |
| COT `frtsVidmemSize` | exact 0x100000 (0xd9); 2 MB rejected | prior art 05.4, 05.5 |
| COT `frtsVidmemOffset` | relocatable, 128K-aligned, >=1 GiB window booted | prior art 05.6, 05.7, 05.9, 05.10 |
| resume COT re-verification | FSP re-hashes the FMC on resume (0x377) | `vm-lab.md` 2026-12-03 (late 4, addendum 2) |
| resume `frtsVidmemSize != 0` | semantic refusal 0x89 (Keep-WPR required) | `vm-lab.md` addendum 5 |
| WprMeta magic/revision/sizeOfBootloader/manifestOffset | 0x827/0x828/0x82e/0x836/0x841/0x885 | prior art 05.11, 09.1, 09.8 |
| WprMeta code/data offsets, signature size, fbSize | inert | prior art 05.23, spec 09 |
| WprMeta `verified` on initial boot | no bypass with a tampered image | prior art 05.11, 05.15 |
| WprMeta radix3 pointer | effectively pinned (0x83e) | prior art 09.5; 595 native matrix |
| WprMeta nonWprHeapSize / gspFwHeapSize | 1:1 layout levers, no WPR exposure | prior art 05.13, 09.7 |
| bIsGspRmBoot = 0 | refused (0x1c / 0x821) | `vm-lab.md`; 595 native matrix |
| signature block slots 0/1 vs 2/3 | 0/1 verified, 2/3 inert; info 1 vs 2 | prior art 09.2 |
| signature record size +0x10 | window [0x180,0x200]; above -> 0xaaa | prior art 09.3 |
| signature table 0x814/0x818/0x81c, mode 0x87c | validated; mode {1,2}; 0xa0f | prior art 09.4 |
| signature block header +0x00/+0x04/+0x08/+0x0c | no effect with stock pointer (0x20002, 0xffff, 0, 0x100 all boot) | prior art 09.3 |
| signature pointer | host pointer, 4-byte aligned, first-word marker; second allocation honoured | prior art 09.6; our SIGBUF=1/2 (`vm-lab.md`) |
| bootloader image bytes | authenticated end to end (0xaff info 0xb) | prior art 02.2, 05.2, 09.9 |
| GspRmBoot manifest pre-auth parse | none (image is raw ciphertext) | prior art 05.23 |
| FMC container header | hash-bound, magic change also 0x33; not a pre-auth parser | prior art 05.19 |
| FMC container TOCTOU | hash 0..42 ms, decrypt/second pass 42..85 ms; after second pass host flips are ignored; dirty 0x177 state | `vm-lab.md` 2026-12-03 FMC race |
| radix3 TOCTOU | hash read ~136 ms; execution copy earlier; post-hash flips clean | `vm-lab.md` 2026-12-04 |
| SR state crypto/integrity | ciphertext position-dependent; no integrity, but no chosen plaintext; 0xa6/0xa8 gates | `vm-lab.md` SR sections |
| BooterLoad/BooterUnload ucode archives | unreachable on GB202 (see 1.1) | source below |
| Direct host-driven FMC bootstrap | reset-PLM deadlock; host cannot lower 0x1103c4 level-0 enables | prior art 02.2, spec 01 boot-chain |
| SEC2 "booter" image | no GB20x SEC2 booter ships; SEC2 DMEM/IMEM empty/blocked | prior art 07.1/07.2, 03.1, spec 01 |
| FSP command framing / TX length | host-controlled; C13 open, needs sacrificial card | prior art C13 |

### 1.1 Why the booter ucode archives are not a path on GB202

`/root/research/gb202/src580p/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c:4076-4108`
allocates `pBooterLoadUcode` / `pBooterUnloadUcode` only when
`pKernelGsp->bPartitionedFmc == NV_FALSE`. The generated HAL field sets
`bPartitionedFmc = NV_TRUE` for GB202 (and GB20B/GB20C, GB100/GB102, GH100):
`/root/research/gb202/src580p/src/nvidia/generated/g_kernel_gsp_nvoc.c:447-456`.
The only execution HAL, `kgspExecuteBooterLoad_TU102`, exists only in
`.../gsp/arch/turing/kernel_gsp_booter_tu102.c:86-129`; the Hopper bootstrap path
(`kernel_gsp_gh100.c:832-876`) has no booter-execute branch at all. Forcing
`bPartitionedFmc = false` would therefore only allocate dead memory; it cannot
execute the archive on Hopper/Blackwell. The CMP170HX `BooterLoadUcode`
unbounded-signature class has no GB202 carrier in this driver.

### 1.2 Why the 0x1000 signature block header is not a new surface

The block layout in both 595 and 615 packages is byte-identical in the header:

```
0x000: 0x00020001  0x004: 0x000008c8  0x008: 0x0000000c
0x00c: 0x00000101  0x010: 0x00000200
0x014/0x214/0x414/0x614: four 0x200 slots (0x180-byte record + 0x80 pad)
0x814: 0x00010001 0x818: 0x00020001 0x81c: 0x00000001
0x87c: mode (1), 0x880: firmware-specific length/flag, 0x884: flag
```

Prior art varied +0x00 (0x20002), +0x04 (0x8cc, 0xffff, 0), +0x08 (0x0d,
0xffff, 0), +0x0c (0, 0x100) with the stock pointer and all boot; the FMC only
uses +0x10 (record size), the slot contents, the table at 0x814, and the
0x87c/0x880/0x884 tail. A second host buffer at a host-chosen pointer is already
proven (our SIGBUF), but its content is still host-controlled, so it adds no new
input. A valid mode-2 layout remains unknown, but every mode-2 attempt so far
reaches authentication and fails; forging that record needs the fused key, not
a parser bug. Do not spend bench time here.

---

## 2. Candidates, ranked by probability of yielding PL3 execution

The ranking is deliberately pessimistic. For each candidate: mechanism and
source evidence; why it is not already covered; concrete bench experiment;
observable; cost/risk; falsification.

### C1. ACR boot-parameter truncation/overflow: `gspRmDescSize`, `wprCarveout*`, `target`

**Mechanism.** Before WprMeta, the FMC receives a 0x50-byte
`GSP_FMC_BOOT_PARAMS` block from host sysmem (COT
`gspBootArgsSysmemOffset`, or the direct-bootstrap mailbox). It reads a
descriptor whose address, size and aperture are host fields:

- `/root/research/gb202/src580p/src/nvidia/arch/nvalloc/common/inc/gsp/gspifpub.h:58-84`
  (`target`, `gspRmDescSize`, `gspRmDescOffset`, `wprCarveoutOffset`,
  `wprCarveoutSize`, `bIsGspRmBoot`; 595 adds `bInstInSysMode` at
  `/root/research/gb202/src595/src/nvidia/arch/nvalloc/common/inc/gsp/gspifpub.h:74`).
- 580 layout (NvBool is `NvU8`,
  `/root/research/gb202/src580p/src/common/sdk/nvidia/inc/nvtypes.h:272`):
  `initParams` 0x00, ACR params at 0x08: target 0x08, descSize 0x0C,
  descOffset 0x10, carveoutOffset 0x18, carveoutSize 0x20, bIsGspRmBoot 0x24,
  bInstInSysMode 0x25 (padding in 580); gspRmParams 0x28; SPDM 0x38;
  rmMem 0x48; total 0x50.
- Driver source: `.../gsp/arch/hopper/kernel_gsp_gh100.c:445-461` fills only
  descOffset/descSize/target and bIsGspRmBoot; **wprCarveoutOffset/Size are
  never written and stay zero**. The boot-parameter block itself is 0x50 bytes
  (`.../gsp/arch/hopper/kernel_gsp_gh100.c:163`). The WprMeta descriptor it
  points at with `gspRmDescOffset` is a separate 0x1000-byte page whose first
  256 bytes are zeroed (`.../gsp/arch/turing/kernel_gsp_tu102.c:121-135`); the
  rest of that page is not explicitly initialized, so a `gspRmDescSize` above
  0x100 makes the FMC read uninitialized host memory past the real struct
  (a small info-leak/copy-length surface), and a size below 0x100 truncates the
  struct fields.
- Prior art explicitly lists this as unmapped: `/root/research/bf16/specs/09_fmc-parsers.md:213`
  ("The ACR and `wprCarveout*` boot-parameter fields are not mapped") and
  `/root/research/bf16/IDEAS.md:671-681` ("Unvaried boot fields").
- The only data point is prior art/our case 20: `gspRmDescSize = 0x2000`
  -> early refusal (0x1c on 580, 0x824 on 595). That is 32x the real struct;
  the small/large window, the page-crossing offset and the carveout fields
  were never varied.

**Why not covered.** Single-field WprMeta fuzzing did not touch this block; the
COT field matrix touched `gspFmc/frts/bootArgs` offsets, not the ACR descriptor
length or the carveout. `gspRmDescSize` is the closest GB202 analogue of the Ada
`BooterLoadUcode` host-controlled length: a pre-auth length word parsed by the
secure partition.

**Experiment (595 native stack first; then 580).**

1. Use the 595.99.02 native stack that is now healthy (its FMC/booter/GSP-RM
   are version-matched). Add a runtime registry-driven override in
   `kgspSetupGspFmcArgs_GH100` for the ACR fields (one field per boot, like the
   existing BF16Wpr harness; set them after the normal fill, before
   `kfspSendBootCommands`).
2. `gspRmDescSize` sweep: 0x00, 0x08, 0x10, 0x20, 0x40, 0x80, 0xC0, 0xF0,
   0x100 (stock), 0x101, 0x180, 0x200, 0x400, 0x800, 0x1000, 0x1001. Keep the
   stock WprMeta content in the first 0x100 bytes of the descriptor page.
   Record: PBUS scratch 0x14DC, PGSP mailbox0/1, NVDM error, time from COT send
   to first error, number of retries, whether `kbifInitLtr` appears.
3. Multi-field truncation: for sizes < 0x100, fill only the first `size` bytes
   with the stock WprMeta and leave the rest zero (the page already is). If the
   FMC accepts a size below the offset of `sysmemAddrOfSignature` (0x40) or
   `verified` (0xF8), it may use zero/default values for those fields. Then, on
   a second attempt, supply a tampered bootloader/radix3 image and see whether
   authentication is skipped (0xaff disappears).
4. Page crossing: point `gspRmDescOffset` at `page_end - 0x80` with sizes
   0x100..0x400 (use a driver-patched descriptor allocation so the next physical
   page is known/controlled). A linear read beyond the page, or a refusal,
   reveals whether the size is a copy/hash length or only a bound.
5. `wprCarveoutOffset/Size`: values 0x40000000/0x4000000, the predicted FRTS
   base, `fb_end - 0x4000000`, and `0`/`0x1000`; sizes 0, 0x100000, 0x4000000.
   After each boot, read the layout probe (`_kgspSetFwWprLayoutOffset` output)
   and GSCI; in the guest, use the PRAMIN tools to test whether the requested
   carveout page is readable/writable from the host. The jackpot is the FMC
   placing WPR2 outside the armed firewall, which would reopen the host WPR
   patch route that was closed in `vm-lab.md` (L0).
6. `target`: 0 (stock coherent sysmem), 1 (noncoherent sysmem), 2 (local FB)
   with the same offset, then target 2 with offset 0 / FRTS base. A new code
   here is a new parser branch; target 2 + offset pointing at a host-writable
   FB page tests whether the FMC accepts FB-resident WprMeta.
7. `bInstInSysMode` (595+, offset 0x25): set to 1 with stock images and with a
   tampered radix3; watch for a load/execute-from-sysmem path. This field is a
   known candidate in `vm-lab.md` ("inst-in-sys ... 验证/执行分离可 TOCTOU");
   it is listed here because the 595 native stack makes it one line and one boot.

**Observable.** New early error code (anything other than 0x824/0x1c for a
non-stock size), a hang before the normal error latency, a changed layout
(GSCI `frts`/`nonWprHeap` moving with wprCarveout), host PRAMIN read of the
carveout returning real FMC/booter bytes instead of `0xbad0ac00`, or a clean
boot of a tampered image after a truncated descriptor.

**Cost/risk.** 2-4 days; VM only. Boot failures can wedge PCIe and require a
host `vmup.sh`/reboot, not card damage. Do not run this on the physical host.

**Falsification.** All non-0x100 sizes return the same early code; target and
carveout changes leave the layout bit-identical and PRAMIN at the requested base
still returns `0xbad0ac00`; then the ACR descriptor is a fixed 0x100 struct with
a single exact-size check and this candidate closes.

**P(PL3): ~8-12%.** It is the only unmapped pre-auth length field in the chain;
if the FMC copies `gspRmDescSize` bytes into a fixed DMEM/stack struct, this is
the Ada class. If it only bounds a field-by-field read, it drops to ~2%.

---

### C2. 615-only fields: `magic`/`size` ABI, `bScrubCbcSr`, `bIcuEnabled`, `pagingConfig`

**Mechanism.** 615 changes the FMC boot ABI and adds host-controlled switches:

- `GSP_FMC_BOOT_PARAMS` grows to 256 bytes with `magic = 'FMC '`,
  `size = sizeof(struct)`, and reserved padding:
  `/root/research/gb202/agents/sec-parsers/src615/src/nvidia/arch/nvalloc/common/inc/gsp/gspifpub.h:127-152`.
  Offsets: magic 0x00, size 0x04 (u16), initParams 0x20, ACR params 0x40
  (target 0x40, descSize 0x44, descOffset 0x48, carveoutOffset 0x50,
  carveoutSize 0x58, bIsGspRmBoot 0x5C, bInstInSysMode 0x5D, bIcuEnabled 0x5E,
  bScrubCbcSr 0x5F), gspRmParams 0x80, SPDM 0xA0, rmMem 0xC0, total 0x100.
  The driver sets magic/size and `bIcuEnabled`/`bScrubCbcSr`:
  `.../gsp/arch/hopper/kernel_gsp_gh100.c:506-510, 546-548`.
- `bScrubCbcSr` is TRUE only on cold boot/FLR/hibernate; FALSE on GC6 exit and
  non-hibernate PM resume (`.../gpu/arch/blackwell/kern_gpu_gb20b.c:497-522`).
  It is a host-controlled byte telling the ACR whether to scrub CBC secure
  registers. If the host forces FALSE on a cold boot, the ACR takes the "warm"
  branch: it may skip scrubbing (and, if the ACR uses scrub presence as a proxy
  for "state is valid"), it may also skip re-initialization or re-verification.
- `bIcuEnabled` selects "ICU-based authentication" (615 only). On a part without
  ICU fuses the host can still set it; an alternate authentication path that
  fails open would be a direct bypass.
- `pagingConfig` is written into the former `padding[2]` of WprMeta
  (`.../gsp/gsp_fw_wpr_meta.h:195-196`; populated at
  `.../gsp/arch/hopper/kernel_gsp_gh100.c:459` from registry
  `RmGspPagingConfig`, `/root/research/gb202/agents/sec-parsers/src615/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c:4729-4757`).
  GB202 reports `bImemPagingSupported = TRUE`
  (`.../generated/g_kernel_gsp_nvoc.c:490-493`). If INIT_CODE/RM_CODE paging is
  enabled, code pages can be faulted in after the one-shot image authentication.
  If the page-in source is the host-writable radix3 sysmem image, authentication
  and execution split: modify a page after the hash and let the booter/GSP-RM
  fault it in. This is the 615 analogue of the radix3 TOCTOU, but with an
  officially supported "load pages later" switch.

**Why not covered.** Prior art and our matrix stopped at 595. Our 615 source
diff shows these fields do not exist in 580/595/610; the 615 FMC image is a
different build (same 0x37000 code / 0xE800 data sizes and the same prod key
`048bf118...`, but 285,933 of 287,304 bytes differ — extraction below), so a
615-specific parser cannot be inferred from 595 results.

**Experiment.** Two stages.

*Stage A (cheap, no 615 native stack):* inject the 615 GB202 prod FMC container
into the 595 native driver with the existing BF16FmcInject harness. The FSP
accepts same-chip/same-prod-key cross-version FMCs (proven for 595 in
`vm-lab.md`). Patch the 595 driver to emit a 615-layout 0x100-byte boot-param
block (allocate 0x100 and place fields at the offsets above) with stock WprMeta
behind `gspRmDescOffset`. The FMC will reject the 595 booter later, but the
boot-parameter parser runs first. Sweep `magic` (stock / 0 / 0xdeadbeef),
`size` (0x50, 0x60, 0x70, 0x80, 0x90, 0xA0, 0xB0, 0xC0, 0xD0, 0xE0, 0xF0, 0x100,
0x101, 0x200, 0x1000), and `bIcuEnabled`/`bScrubCbcSr`. Record the first error
code/timing. A size that is accepted and changes the subsequent error is the
signal; a size of 0x50 being accepted as a legacy 580/595 layout would be an ABI
confusion worth chasing.
*Stage B (615 native stack, needed for the full-boot effects):* build 615.78.08
in the guest (same open module, kernel 6.8; the 615 firmware and GSP-RM are in
`/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08`). Boot with
`bScrubCbcSr = FALSE` on a cold boot, stock first, then with a tampered
bootloader/radix3 byte; if the tampered image boots, the scrub/warm branch
skipped authentication. Repeat with `bIcuEnabled = TRUE`. For paging, set
`RmGspPagingConfig = 0x3` (INIT_CODE|RM_CODE) and then 0x1F, boot stock, and
race a radix3 code page after COT with a marker payload; also check whether the
hash/copy timing changes versus paging off.

**Observable.** A1: 615 FMC accepts magic/size and returns a 615-specific error;
size < 0x100 accepted or magic ignored. B: a tampered image boots with
`bScrubCbcSr=0` or `bIcuEnabled=1`; a post-COT radix3 code modification executes
or faults with paging enabled; scrub logs change.

**Cost/risk.** Stage A 1-2 days with the existing injection harness; Stage B
3-5 days (615 build + firmware + init args). VM only; low card risk.

**Falsification.** 615 FMC demands exact magic and size 0x100 and ignores
bIcu/bScrub; cold boot with bScrubCbcSr=0 still rejects a tampered image at
0xaff; paging bits change nothing in the auth/copy order.

**P(PL3): ~5-8%.** The bScrub "warm branch on a cold boot" is the most
interesting check-skip hypothesis, but it may only skip a key scrub; paging is
likely a PL2 feature. The ABI-size confusion is cheap and could reveal a legacy
parser path.

---

### C3. Plaintext radix3 ELF/manifest structural parsing before authentication

**Mechanism.** The GSP-RM image (`pGspUCodeRadix3Descriptor`) is host-built from
the plaintext `.fwimage` bytes (`kernel_gsp.c:4884, 4912-5075`), and its ELF
headers, program headers, section headers and libos manifest are plaintext in
sysmem. The FMC/booter must at least locate the loadable segments and the entry
point. Prior art established that for the *encrypted* GspRmBoot image there is
no pre-auth manifest parse (`/root/research/bf16/experiments/05_fmc-fsp-boot-inputs.md`
05.23), but the *plaintext* GSP-RM image was never probed structurally: every
mutation so far was a byte flip that drew 0xaff, with no check of whether a
malformed ELF header produces an earlier fault.

The relevant plaintext ELF headers in the 595 package
(`/root/research/gb202/driver595/extract/firmware/gsp_ga10x.bin`, `.fwimage` at
file 0x40) are at `.fwimage` offsets 0x6e000, 0x95000, 0xbd000, 0xec000,
0x11b000, 0x14a000, 0x178000, 0x183000, 0x18f000, 0x10fe000, 0x11b9000; the
module at 0x6e000 has a normal ELF64 header with `e_phoff=0x40`, `e_phnum=3`.
The first 0x1000 bytes at `.fwimage` 0x0 are high-entropy (7.0 bits/byte), so the
first stage may be the booter-encrypted part; the later modules are plaintext.

**Why not covered.** Prior art's parser work covered WprMeta and the signature
block; its radix3 work covered the pointer pin and a TOCTOU that concluded the
execution copy is earlier. Nobody varied `e_phoff`, `e_phnum`, `e_phentsize`,
`p_offset`, `p_filesz`, `p_memsz`, `p_vaddr/p_paddr`, section counts, or the
libos manifest counts/sizes *before* boot and looked for a pre-auth fault.
If the bootloader parses any of these to size its copy or to find modules before
verifying, a large `p_memsz`/`p_offset`/`p_filesz` is a direct memory-safety bug
in the PL3 bootloader (the Ada analogue, but on a plaintext image).

**Experiment.**

1. Locate the exact `.fwimage` offsets in the *guest's* 580.173.02 firmware
   (the local 595/615 packages are references; the guest file is the one the
   driver loads). The existing `mksec.py`/section parser and `readelf -SW` are
   enough.
2. Patch one structural field at a time in `.fwimage` (the driver copies it to
   radix3; the COT hash covers the FMC container, not this image): ELF
   `e_phoff`, `e_phnum`, `e_phentsize`, `e_shoff`, `e_shnum`, `e_entry`;
   program-header `p_type`, `p_offset`, `p_filesz`, `p_memsz`, `p_vaddr`,
   `p_paddr`; manifest module count/name-table offset/entry sizes.
   Use values: 0, 1, 0x40, 0xFFFFFFFF, 0x7FFFFFFF, and offsets just outside the
   image.
3. Boot each with stock COT/signature/WprMeta. Record the FMC error code,
   partition/info, the time from COT send to the fatal error, and whether the
   failure precedes the ~136 ms hash read measured in `vm-lab.md`.
4. If any mutation yields a code other than 0xaff, a hang, or a markedly earlier
   fault, combine the structural field with a matching `sizeOfRadix3Elf` and a
   crafted program header to test whether the bootloader copies/executes from a
   host-chosen offset before the hash completes.

**Observable.** 0xaff at the normal latency (parse after auth, close);
a new code, a hang with no FMC error, a crash PC, or an error before the hash
completes (pre-auth parse, open). If the bootloader faults on a malformed ELF
before auth, the same field with a carefully chosen value is a PL3
memory-corruption candidate.

**Cost/risk.** 1 day for the sweep (one boot per field, ~2-3 min each in the
VM); auth failures leave WPR2 armed, so `vmup.sh` between runs. Low card risk.

**Falsification.** Every structural mutation returns 0xaff at the same latency
as a byte flip; the bootloader verifies the whole image before touching the
ELF/manifest.

**P(PL3): ~4-7%.** Cheap and genuinely un-probed; the main risk is that the
bootloader is written defensively and simply hashes first.

---

### C4. Radix3 copy-vs-hash window and PTE aliasing (TOCTOU)

**Mechanism.** `vm-lab.md` (2026-12-04) measured: a byte flip at 60 ms after COT
is caught (0xb), at 170 ms it is clean; the hash read for the measured byte is
about COT+136 ms, the FMC boots at about +155.8 ms, and the error is reported at
+276 ms. The execution copy is "another, earlier copy"; flips after the hash do
not change execution. The tests that held a malicious value across the early
window were clean for windows 0-8 ms and 0-60 ms, and the notes concluded the
copy precedes host-reachable flips.

The untested gap is 60-136 ms with a **flip-and-restore**: hold a modification
only while the FMC's execution copy is being made, then restore the original
bytes before the hash pass reads them. If the copy and the hash are separate
passes, the hash passes on the stock bytes and execution uses the modified
copy. The same idea has a cleaner variant: modify the **radix3 page-table
entries** (the PTEs are host-built and plaintext) to alias a code page to a
second host page containing the payload, then restore the PTEs before the hash.
The hash walks the logical image through the PTEs; the execution copy made
earlier used the malicious PTEs.

Because the radix3 image is plaintext, the payload is chosen code, not a
ciphertext guess (unlike the GspRmBoot image, where an unknown cipher makes a
TOCTOU copy useless).

**Why not covered.** The notes' windows are 0-8 ms and 0-60 ms held, and post-hash
single flips; no flip-and-restore across 60-136 ms and no PTE manipulation.
The notes' conclusion "host-reachable flips land after the copy" is an
inference from the entry byte; the copy time of other offsets is not mapped.

**Experiment.**

1. Reuse the BF16_RACE harness anchored to the radix3 data region (ANCHOR=5) and
   to the PTE region (ANCHOR for `pRadix3Buf + radix3[2].offset`), with a
   write/restore thread rather than a held flip.
2. Payload: a 4-instruction marker in a plaintext code segment that writes a
   unique 64-bit value to a known non-WPR FB or sysmem address (the notes'
   marker scheme). Keep the image hash stock after restore.
3. Scan `t_on` 40..130 ms and `t_off` 131..150 ms in 5 ms steps, first with the
   data flip, then with a PTE swap to a second host page containing the marker
   payload. Each run: boot, check the marker and `kbifInitLtr`.
4. If a marker appears, the stage/privilege must be identified: check the crash
   PC if it crashes, and use a payload that reads a PL3-only register/PLM gate
   (e.g., attempt a FEAT/PLM read) only after execution is proven.

**Observable.** Marker written, or a crash at an address inside the payload;
clean boot means the copy is before 40 ms or after 150 ms (then the model is
confirmed and the surface closes).

**Cost/risk.** 1-2 days of automated runs; each run is a VM boot. Auth failures
wedge WPR2; `vmup.sh` between runs. Low card risk.

**Falsification.** No window produces a marker or an anomalous crash; every
window either 0xb or clean boot. That would confirm the notes' conclusion and
close the last TOCTOU gap.

**P(PL3): ~2-4% (P(arbitrary PL2): ~10-20%).** The clean 0-8/0-60 ms windows
may mean the copy is before the scan window, in which case C4 is negative; they
may also mean only that the copied byte was outside those windows. Even a win
executes the GSP-RM/bootstrap image, which is probably PL2, not the FMC.
Include it because it is the only way to get *chosen* code into the earlier
copy and it tests the central assumption of the radix3 work.

---

### C5. COT sysmem-side FRTS size and pointers

**Mechanism.** `NVDM_PAYLOAD_COT` has both vidmem and sysmem FRTS fields
(`/root/research/gb202/src580p/src/nvidia/inc/kernel/gpu/fsp/kern_fsp_cot_payload.h`).
The driver sets `frtsSysmemOffset` and `frtsSysmemSize` from the 1 MB sysmem
buffer (`kern_fsp_gh100.c:1402-1403`) and `frtsVidmemOffset/Size` separately
(`:1459-1466`). Prior art varied only the vidmem pair: exact 0x100000,
128K-aligned, relocatable (0xd9/0xd6). `frtsSysmemSize` is never read by that
work, and `gspBootArgsSysmemOffset`/`frtsSysmemOffset` are not covered by the
COT hash.

If the FSP uses `frtsSysmemSize` as the length of the sysmem-to-vidmem FRTS copy
(or as a sysmem read length), a value larger than 0x100000 is an FSP-side copy
overflow into the region above the 1 MB FRTS (PMU reservation / VGA workspace /
end of FB) using host-controlled bytes. If the FSP accepts an FB or MMIO
physical address in `frtsSysmemOffset`, the same copy becomes a cross-aperture
read/write probe (a way to move WPR/FB contents into host-visible FRTS, or to
write host bytes into FB at a chosen offset). The multi-field combination
`frtsVidmemOffset` (host-chosen relocation) + oversized sysmem size is the
interesting one: the vidmem base is relocatable, so the copy destination can be
pushed toward the WPR.

**Why not covered.** Prior art's FRTS work is entirely `frtsVidmem*`; the COT
field matrix in `fsp-rpc-notes.md` mentions frts pointers but records no result,
and the sysmem size is a distinct field.

**Experiment.** Hook `kfspPrepareBootCommands_GH100` after the payload is built
(or the send point) and override one field per boot:

1. `frtsSysmemSize`: 0, 0x1000, 0x100000 (stock), 0x200000, 0x400000,
   0x1000000, 0xFFFFFFFF; keep `frtsSysmemOffset` at the driver's 1 MB buffer
   (the FSP may read beyond it into adjacent host memory).
2. `frtsSysmemOffset`: an FB physical address (e.g., 0x40000000 with a marker
   written there), an address in the FMC/radix3 sysmem buffers, and a page just
   below/above the driver buffer.
3. `gspBootArgsSysmemOffset`: point it at a second host page with a crafted
   `GSP_FMC_BOOT_PARAMS`, then at the FMC/WprMeta pages, and at an FB address.
4. Record FSP NVDM error/timing and, after a clean boot, dump the sysmem FRTS
   buffer and test whether the marked FB content was copied into it; use PRAMIN
   to check the vidmem region above the FRTS for changed bytes.

**Observable.** A new FSP error code for a bad sysmem size/address; a boot where
the sysmem FRTS buffer or the vidmem neighbor contains the marker (cross-aperture
copy); a crash/hang when the copy walks into the WPR.

**Cost/risk.** 1 day with the existing COT hook. COT auth failures wedge WPR2;
`vmup.sh` between runs. Medium risk of PCIe wedge on repeated failures.

**Falsification.** FSP rejects any non-stock sysmem size/address with a
structured code, or silently ignores the sysmem size (only the vidmem pair is
used); no marker movement.

**P(PL3): ~2-4%.** The FSP is more privileged than PL3; a copy overflow there
could be worse, but this is blind and the FSP is likely defensive.

---

### C6. `sizeOfBootloader` 0x836 boundary (16-256 MiB)

**Mechanism.** Prior art 09.1 showed aligned values 0x1000..0x1000000 reach
image authentication (0xaff), stock boots, 0x10000000 (256 MiB) draws 0x836, and
the boundary between 16 and 256 MiB is unmapped. `sizeOfBootloader` is a
host-controlled length used by the FMC before/around the bootloader
authentication. If the FMC hashes or copies a large aligned length from
`sysmemAddrOfBootloader`, values just below the cap are a large pre-auth read
(DMA) from host physical memory; if the copy destination is a fixed WPR/DMEM
buffer, this is a length overflow. Prior art's 0x1000000 test reached auth and
failed 0xaff, which says the read happened but not whether it was a copy.

**Experiment.** Aligned values 0x2000000, 0x4000000, 0x8000000, 0xC000000,
0xF000000, 0x10000000 on the 595 native stack with the stock bootloader image at
the buffer start; record the error code and the time to error. If 0x836 appears
at a threshold, map it. If an aligned value is accepted into auth, check whether
the error latency scales with the size (pure hash) or shows a new failure
(copy/overflow); add `bootloaderCodeOffset/DataOffset` combinations to see if
the code is parsed from beyond the stock 0x35000 image.

**Observable.** 0x836 at a specific threshold vs 0xaff; a size-dependent
latency cliff; a hang or a different code for a value that fits the WPR budget.

**Cost/risk.** 5-8 boots, 1 hour; auth failures wedge. Low.

**Falsification.** Every aligned value below 256 MiB returns 0xaff with
hash-time scaling, and 0x836 is a simple `size >= 256MiB` check; close.

**P(PL3): ~1-3%.**

---

### C7. SEC2 COT mailbox (source-reachable only with patched constants)

**Mechanism.** GB20B has a full SEC2 COT path:
`ksec2SetupGspImages_GB20B` / `ksec2PrepareBootCommands_GB20B` /
`ksec2SendBootCommands_GB20B`
(`/root/research/gb202/src580p/src/nvidia/src/kernel/gpu/sec2/arch/blackwell/kernel_sec2_gb20b.c:729-1130`),
selected when the FSP object is absent or its GSPFMC COT is disabled
(`.../gsp/arch/hopper/kernel_gsp_gh100.c:796-808, 852-876`). The property
`PDB_PROP_KSEC2_BOOT_GSPFMC` defaults TRUE for GB20B/GB20C
(`.../generated/g_kernel_sec2_nvoc.c:446-456`), and `RmDisableCotCmd` sets both
the FSP and SEC2 GSPFMC-disable bits (`kernel_sec2.c:118-125`). This is a
distinct mailbox/transport from the FSP EMEM channel, and prior art only
investigated a SEC2 *booter image*, not this COT path.

However, two source facts make it a dead end with stock code:

1. The SEC2 HAL hardcodes `cotPayloadSignatureSize = 384` and
   `cotPayloadPublicKeySize = 384` for all chips
   (`.../generated/g_kernel_sec2_nvoc.c:471-476`), while the GB202 FMC bindata
   for the GSP-RM path has a 96-byte signature and 97-byte key
   (`.../generated/g_kern_fsp_nvoc.c:257-278`; our extraction of the 595/615
   containers confirms 96/97). `ksec2SetupGspImages_GB20B` asserts equality
   (`kernel_sec2_gb20b.c:806, 811`), and `NV_ASSERT_OR_GOTO` evaluates and
   jumps in release builds (`.../inc/libraries/utils/nvassert.h:385`), so the
   stock SEC2 COT setup fails before send.
2. Prior art found SEC2 DMEM zero/IMEM blocked and no GB20x SEC2 booter; the
   nova-core documentation says no SEC2 involvement on Hopper/Blackwell
   (`/root/research/bf16/specs/01_boot-chain.md` SEC2 section). Our C28 probe
   saw SEC2 DMEM activity only while the FSP COT was in flight, consistent with
   a port alias to the same management partition rather than an independent
   parser.

**Experiment (only if the above is not enough).** Patch the SEC2 payload sizes
to 96/97 (or bypass the equality asserts), add a build-time switch that prefers
the SEC2 branch in both `kgspPrepareForBootstrap_GH100` and
`kgspBootstrap_GH100`, and boot with stock SEC2 EMEM registers. Record whether
SEC2 answers (`NV_PSEC_MSGQ`), the error code, PBUS scratch, PGSP mailbox0,
target-mask release, and `kbifInitLtr`. If it answers and boots, run the C1
matrix through SEC2 and diff the codes against FSP.

**Observable.** Silence/timeout (likely: no independent SEC2 parser), the same
FSP error codes (same firmware behind a proxy), or a new code (a second parser).

**Cost/risk.** 1 day of driver patching; low-medium. Repeated COT failures can
wedge PCIe.

**Falsification.** SEC2 never answers, or answers with identical FSP codes and
latencies for every mutated field. Then the SEC2 path is an unused transport and
adds no parser.

**P(PL3): ~1-3%.**

---

### C8. 570-era FMC downgrade (same prod key)

**Mechanism.** The FSP binds the FMC to chip + production key, not to a version:
595.99.02's GB202 FMC is accepted by 580 hardware/FSP (proven, `vm-lab.md`), and
the 570.86.16/570.144 GB202 FMC shares the same 97-byte prod key (prior art
issue #4, `fsp-rpc-notes.md`). An older FMC is an older PL3 parser: checks added
between 570 and 580/595 (ACR descriptor size, signature window, manifest rules)
may be absent or weaker. The blocker in our notes was that public
linux-firmware ships only the image, not the SIG/HASH/PKEY arrays; the full
570 driver `.run` contains them in `kernel-open/nvidia/nv-kernel.o_binary`, and
the bench can download it from `download.nvidia.com` (the 595 package was
obtained this way).

**Why not covered.** Prior art's own top open question (`IDEAS.md`, "Cross-version
differential") and our `vm-lab.md` deprioritized it for lack of the envelope.
The 595/615 cross-version work is the *newer* direction and cannot answer
whether 570's parser is weaker.

**Experiment.** Download 570.86.16 (or 570.144) `.run` on the bench, extract
`nv-kernel.o_binary`, scan for the GB202 FMC container + envelope (magic
`03 04 48 00`, envelope 0xF8 bytes before: pkey 97 / pad / sig 96 / hash 48),
and confirm the pkey equals `048bf118...`. Inject the 570 FMC via BF16FmcInject
into the 580 driver; confirm the FSP accepts the COT (st=0). The 580 booter will
likely be rejected by the 570 FMC (like 595's 0x841); if so, extract the 570
GB202 `GspRmBoot` image/descriptor from the 570 source tag's generated bindata
and inject it with BF16BooterInject. If the 570 booter + 570 FMC still fail
against the 580 driver's init args, replace the firmware with the 570
`gsp_ga10x.bin` and/or build a 570 native stack (the 570 source is downloadable
by tag). Run the C1 matrix and the prior-art signature/WprMeta matrix on the 570
FMC and diff the codes.

**Observable.** 570 FMC accepted by the FSP; a 570-specific error code set; a
mutation that 580/595 reject but 570 accepts.

**Cost/risk.** 2-4 days (download + extraction + injection; the 570 native
stack only if needed). Low card risk.

**Falsification.** The FSP rejects the 570 container (unexpected: same key and
chip), or the 570 parser's checks are identical to 580 for every probed field,
or the 570 booter/GSP-RM cannot be made to run under any available driver.

**P(PL3): ~3-6%.** The 570/580 FMC code sizes are the same generation
(0x25800), so 570 may not be materially weaker; but it is the only dated older
parser that can be made mutable on this card.

---

### C9. Remaining un-mapped WprMeta fields (low value)

`bootCount`, `flags`, `gspFwHeapVfPartitionCount`, `sysmemAddrOfCrashReportQueue`
/ `sizeOfCrashReportQueue`, `vgaWorkspaceSize`, and `verified` on the SR resume
path were never varied (prior art's matrix covers magic/revision/sizes/addresses,
not these). Cheapest test: 595 native, one field per boot.

- `bootCount` is documented as "used to determine whether to load the firmware
  image" (`.../gsp/gsp_fw_wpr_meta.h:139-140`). Setting it to 1 on a cold boot
  could make the FMC skip loading and jump to stale WPR contents; on a retry
  (BF16WprOnce) it could execute what the previous attempt left in WPR2.
- `flags` bits are host-programmed (`GSP_FW_FLAGS_*`, `gsp_fw_wpr_meta.h:235-240`);
  the driver itself sets RECOVERY_MARGIN/SCAN_RECOVERY_MARGIN on retries
  (`kernel_gsp.c:5723-5732`). Test 0xFF and individual bits for layout/scrub
  changes.
- `gspFwHeapVfPartitionCount` non-zero on bare metal could make the FMC
  partition the heap; a mis-sized partition could overlap another region.
- `verified` is closed on initial boot (prior art 05.15) but not on resume; SR
  resume is already limited by the state cipher and internal[] MAC gates.

Expected: mostly inert or structured refusals. Include one combined run only
after the higher candidates.

**P(PL3): ~1-2%.**

---

### C10. FSP management-command payloads (do not do without a sacrificial card)

The FSP exposes NVDM types beyond COT: `HULK 0x11`, `FIRMWARE_UPDATE 0x12`,
`PRC 0x13`, `CAPS_QUERY 0x16`, `ROMREAD 0x1A`, `TNVL 0x1F`, and
`FSP_GSP_COMM 0x21` (`.../fsp/fsp_nvdm_format.h:37-50`). TNVL payload layouts
are published in the open driver (`.../fsp/fsp_tnvl_rpc.h`: caps, attestation
certificate chain, attestation report, lock config), and prior art only sent
empty probes. These are parsed in FSP ROM, which is more privileged than the
FMC, so a bug there is better than PL3 — but the surface is blind, and PRC knob
writes have known persistence (NVIDIA issue #1442: knob writes survived
cleanup, stale WPR2 outlived a power cycle). This is prior art C13 territory and
risks a persistent state change on the only card. Recommend keeping it off the
bench pair unless a sacrificial card/recovery path exists.

**P(PL3/FSP): ~1-2%, impact high, operational risk high.**

---

## 3. Cross-version differential (580 / 595 / 610 / 615)

Only the differences that matter to the secure-partition parsers are listed.

- **595 vs 580.** `GSP_ACR_BOOT_GSP_RM_PARAMS` gains `bInstInSysMode`
  (`.../src595/.../gspifpub.h:74`), unpopulated by the driver (zero unless
  patched). `RM_RISCV_UCODE_DESC` gains `bIsSmp` and `bIsPlicEnabled`
  (`.../src595/src/nvidia/arch/nvalloc/common/inc/rmRiscvUcode.h:86-92`); these
  are firmware-side descriptor fields inside the signed FMC image, not host
  levers in the GSP-RM path. 595 native confirms the same WprMeta/COT checks
  with formatted codes (`vm-lab.md` coordinator update).
- **610 vs 595.** No FMC-boot ABI change in `gspifpub.h` / `gsp_fw_wpr_meta.h` /
  `rmRiscvUcode.h`; the only visible change is the NVLink session-key entry
  (`remoteScfDcfGpuId` -> `remoteGpuClid`/`remoteGpuAlid`,
  `/root/research/gb202/agents/sec-parsers/src610/.../gspifpub.h:150-155`).
  610 is not a distinct parser generation for this work.
- **615 vs 610.** FMC boot ABI grows to 256 bytes with `magic = 'FMC '` and
  `size` (headers and offsets in C2); adds `bIcuEnabled` and `bScrubCbcSr`;
  WprMeta replaces `padding[2]` with `pagingConfig` (same 256-byte size,
  revision still 1); GSP arguments gain magic/size; `kgspGetWprEndMargin`
  is rewritten (615 `kernel_gsp_gh100.c:1310-1350`). The 615 FMC image is a new
  build: same 0x37000/0xE800 code/data, same prod key, but different ciphertext
  (`/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08/kernel-open/nvidia/nv-kernel.o_binary`,
  GB202 prod GB202 FMC at **0x5e18e8**, total 0x46248, flags 0x104, pkey
  `048bf118bbeb9c0f`, SHA-384 matches its envelope). The 595 GB202 prod FMC is
  at **0x52f0c0** in
  `/root/research/gb202/driver595/extract/kernel-open/nvidia/nv-kernel.o_binary`.
  Both are injectable with the existing BF16FmcInject harness.
- **SEC2 ABI.** SEC2's COT size constants remain 384/384 in 580/595/610/615
  while the GB202 FSP/ECDSA values are 96/97; the stock SEC2 COT path is
  therefore dead on GB202 across all versions (C7). The `GSP_FMC_BOOT_PARAMS`
  magic/size exists only in 615; sending a 0x50-byte 580/595 block to a 615 FMC
  is the ABI-confusion probe in C2.

---

## 4. Bench plan (cheapest, highest information first)

1. **C1 descSize window** on the 595 native stack (one field, ~16 boots): map
   whether the FMC requires exactly 0x100 or accepts a range; then the
   truncation + tampered-image combination. This is the single most informative
   new parser probe and costs an afternoon.
2. **C1 carveout/target** (a dozen boots): layout probe + PRAMIN read at the
   requested base. Cheap; closes or opens the WPR-exposure hypothesis.
3. **C3 ELF/manifest structural sweep** (one boot per field): the only
   pre-auth-parse probe on a plaintext image.
4. **C4 TOCTOU window** flip/restore and PTE aliasing: automated, one VM boot
   per point; expect negative but it closes the last timing gap.
5. **C2 Stage A** 615 FMC injection + 0x100 boot-params ABI sweep (1-2 days);
   only if Stage A shows a live 615 parser, invest in the 615 native stack for
   bScrub/bIcu/paging.
6. **C5/C6/C9** cheap field sweeps in parallel on the 595 native stack.
7. **C8 570 downgrade** after the cheap probes; it needs a download and
   extraction, then a parser diff.
8. **C7 SEC2** only as a curiosity after everything else; **C10** only with a
   sacrificial card.

Operational rules from `vm-lab.md` still apply: `vmup.sh` between COT auth
failures; guest `sync` before killing QEMU; no repeated failure loops without a
reset (PCIe wedge); keep the host module/firmware untouched.

---

## 5. What would change the conclusion

- A descSize value below 0x100 accepted into a later stage, or a page-crossing
  read: upgrades C1 to the top and may produce a pre-auth memory-corruption
  primitive in the FMC.
- A 615 cold boot with `bScrubCbcSr=0` or `bIcuEnabled=1` that boots a tampered
  image: direct authentication bypass, C2 becomes the main line.
- A malformed ELF/manifest field that faults before 0xaff: C3 becomes a
  concrete PL3 parser bug hunt.
- A TOCTOU marker in C4: arbitrary code at the bootstrap/GSP-RM stage; determine
  its privilege before celebrating.
- A new error code from wprCarveout/target or SEC2: a new parser branch; stop
  and map it before running more variants.

## 6. Honest assessment

The GB202 chain has been probed hard: the WprMeta/COT/signature parsers are
single-field-complete, the obvious authentication bypasses are closed by the
fused key and the hash binding, and the WPR host-access route is firewalled.
What remains is a small set of pre-auth length/flag fields (C1/C2/C5/C6), one
plaintext structural parse (C3), one timing gap (C4), and an older parser (C8).
Each is cheap enough to try, none is likely. The best expected outcome is a new
error code or a memory-safety primitive in the FMC that can be turned into a
controlled write; the most likely outcome is another set of structured refusals
that closes the remaining map.
