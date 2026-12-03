# Results and evidence

Target: write `FEAT_OVR_PLM` (`0x823804`) and `SS0`/`SS1` (`0x82381c` /
`0x823820`) from PL3 (FMC/ACR/FSP). The registers are PL3-only: PL0 host and
PL2 GSP-RM writes do not land. `docs/lab-log.md` is the chronological record
(Chinese, sections `补1`–`补24`); this file is the consolidated result.

Bench and stacks: see [`bench-setup.md`](bench-setup.md).

## Closed surfaces

### 1. Host (PL0) and GSP-RM (PL2) register writes

- Host BAR0 writes to FEAT/PLM/SS read back unchanged.
- `PLM 0x1FA7CC` normal-state PL0 write is immune; the write mask shows PL3
  ownership (bit 3).
- Evidence: lab-log `补9`; `reports/dma-mmu-mailbox.md`.

### 2. PCI PBI postbox

- The postbox exposes a capability block in config space (`0x9c`, ID `09`,
  PBLS `14`, PBCC `01`), but `GET_CAPABILITIES` gets no response both
  pre-driver and with the 615 driver loaded.
- Host `sysfs` config writes are `EPERM` under VFIO; guest writes reach the
  device and still get no response.
- Evidence: lab-log `补9`, `补10`.

### 3. SMBPBI

- The x16 slot has no SMBus connection to the host.
- In-band FSP `NVDM 0x18` gets no response with every framing tried
  (`[cmd]`, `[taskId][cmd]`, `[taskId][0x18][cmd]`, `[taskId][0x18][0][cmd]`,
  bit-31-cleared, taskId 0, one-byte opcode).
- The driver only treats `NVDM 0x18` as a *response* type and never sends it.
- Public evidence (OpenUBMC, retail 5090) is also negative.
- Evidence: lab-log `补13`, `补15`.

### 4. CC / SPDM

- `0x590` reads 0; the SPDM responder path times out; public analysis suggests
  GeForce has no CC fuse.
- Evidence: lab-log `补13`, `补15`.

### 5. EMEM channel 4 (PMU/SOE)

- Host (PL0) reads `0xBADF5720`; GSP (PL2) reads `0xBADF5723`.
- Queue registers read 0; there is no host data path, so no NVDM request can
  be formed on the PMU/SOE channel.
- Evidence: lab-log `补17`.

### 6. WPR2 host access

- Host reads of WPR2 return the access-denied fill `0xBAD0AC00`.
- Boot timeline: devinit/FWSEC arms WPR2; the FMC/ACR and booter load images
  into it; failed/unloaded boots wipe it to `0xdeaddead` and clear
  `ADDR_LO/HI`. No "loaded but unarmed" host window.
- Error-state WPR2 (after a failed COT) is armed but still not host-readable;
  guest-triggered FLR leaves no readable residue.
- Evidence: lab-log WPR2 sections, `补4`, `补14`.

### 7. Suspend/resume (SR)

- Resume re-verifies the COT hash and fails with `0x377` when the hash is
  changed.
- `GspFwSRMeta` carries an HMAC over the descriptor plus `wprMetaHash`,
  `heapFreeListHash`, and `dataHash`; free heap chunks are excluded from
  `dataHash`. Descriptor tampering therefore fails, and the free-chunk
  exclusion produced no PL3 effect (treated as PL2-bound).
- **The radix3 page table is not covered by that HMAC**: it is host-built
  plaintext in unprotected sysmem. A PTE swap made before the GSP save is
  accepted (resume completes); a swap made after the save is rejected by the
  FMC with `0xa73` (additional info 0), and the guest survives. The simple
  post-save PTE redirect is closed; only a pre-save redirect of a
  host-controlled page remains, and it needs the SR encryption/IV semantics.
  See [`open-items.md`](open-items.md), lab-log `补26`.
- Resume COT unsigned fields hit an FMC semantic check (`0x89`).
- Evidence: lab-log `补5`, `补6`; SR sections; bf16 `specs/01_boot-chain.md`.

### 8. FMC container / COT authentication

- Container binding/hash failure: `0x33`; COT hash auth failure: `0x377`;
  key failure: `0x1db`.
- The FSP accepts a cross-version FMC (e.g. 580 FMC under the 595 stack) but
  the FMC/GSP-RM version coupling then fails (`0x841` / `0xaff`; a 595 GSP-RM
  with a 580 chain panics).
- C20 container-header race: the FSP COT response is at a stable ~42–43 ms;
  flipping the 0x48-byte header after the response boots cleanly (`P63`), while
  flipping at 30 ms fails the hash (`SEND_DONE st=ffff`, RmInitAdapter `0x40`).
  There is no post-hash/pre-consume window.
- Evidence: lab-log `补6`, `补24`; `reports/sec-parsers.md`.

### 9. WprMeta / ACR descriptors (580, 595, 615)

- 580 matrix (one field per boot): magic, revision, `gspRmDescSize=0x2000`,
  `bIsGspRmBoot=0` all fail early with `0x1c`; `bootloaderManifestOffset` →
  `0x8f`; `sysmemAddrOfSignature+0x1000` → `0x1d`; `sysmemAddrOfRadix3Elf`
  → `0x2`; `sizeOfRadix3Elf=0x10000000` → `0x9e`; `sizeOfBootloader=0x100000`
  or bootloader address `+0x1000` → `0xb`.
- `sizeOfSignature`, `bootloaderCode/DataOffset` are inert; `target`,
  `wprCarveout*`, `verified` are accepted or inert.
- `gspRmDescSize` window: `0xF8`, `0x108`, `0x2000` all fail (`0x824` on
  595/615) → the FMC requires exactly `0x100`.
- `gspRmDescOffset` accepts unaligned and page-crossing values: `+0x4`,
  `+0x100`, `+0xf00`, and `+0xf80` with a two-page allocation all boot
  normally (2026-12-03, 595; case 30). No alignment check and no
  page-crossing penalty.
- `sizeOfBootloader`: 4 KiB-aligned values up to 179 MiB reach image
  authentication (`0xaff` info `0xb`); 179.5–256 MiB draw `0x836` info `0`
  before authentication. The boundary is between `0xB300000` and `0xB380000`
  with the stock `sysmemAddrOfBootloader` on this stack, well below the
  "256 MiB" point reported by prior art.
- `pmuReservedSize=0` is accepted by the FMC but fails later at the GSP-RM
  RPC (`NV_ERR_INVALID_ARGUMENT`, `0x62:0x40`) — a PL2 effect.
- `bInstInSysMode=1` has no observable effect on GB202/595 (WPR2 registers
  unchanged).
- 615 FMC ABI: `magic=0`, `size=0xFFFF`, `bIcuEnabled=1`, `bScrubCbcSr=0`
  all still boot a stock image; a tampered image is still rejected at `0xaff`.
- Evidence: lab-log `补7`, `补16`, `补18`, `补23`.

### 10. FSP service surface

- CAPS: only subcommand `0x20` answers
  (`c0000000 1510de7e 00000001 00000016 00000000 00000020`); other subs are
  `0x153`.
- ROMREAD: silent. INFOROM with the old framing: `0xc2`; with the
  gpu-admin-tools framing it reads (see below).
- INFOROM reads work with the gpu-admin-tools framing (subtype `0x03`,
  `0xFF`, 3-byte object name, 16-bit size/offset): BRD, OBD, OEM, IMG and
  RPR answer; the other known tags return `0x9f` and ROM `0x10f`. Reads are
  capped at 0x1000 bytes (MNOC packet) and the offset field is ignored. The
  IMG object carries the card's InfoROM image version `G005.0000.98.01` and
  a devinit-like blob, but Blackwell has no devinit stage and the live
  InfoROM role is persistent PRC storage, so this is not a code path. No
  write or recreate command was sent.
- HULK: error; FW_UPDATE, TNVL: no answer; FSP_GSP_COMM (`0x21`), RM_RPC
  (`0x25`) and GMCAPI (`0x26`): silent.
- The 615 DMEM-log command (`0x06`) times out even with the CMS2 log path
  working.
- Evidence: lab-log `补13`, `补15`, `补18`, `补24`.

### 11. vBIOS / FRTS sysmem image

- With sysmem FRTS forced on, the FSP writes the card's current vBIOS/GFWI
  image (1 MiB, `GFWI` header, vBIOS from `0x2700`, version string at
  `0x3431`) into host-writable sysmem at ~22 ms after the boot args; GSP-RM is
  ready ~0.8 s later.
- The consumer is at most GSP-RM (PL2); a clean "tampered copy executed"
  result was never obtained. The `skip-clear` variant caused a host
  use-after-free/GPF and must not be run.
- C42 (unsigned vBIOS/devinit input) is false on GB202: the open driver does
  not read the ROM (`_395e98` stub); devinit is executed by the FSP from the
  ROM, so the host has no input before the FEAT lock.
- Evidence: lab-log `补19`–`补22`; `reports/vbios-devinit.md`.

### 12. PMU / engines / SEC2

- GB202 PMU block `0x8F4000` reads are blocked; legacy `0x10A000` is a
  poisoned stub. No FECS/GPCCS Falcon at the old addresses; SEC2 IMEM is
  empty/blocked. vBIOS devinit tables are HS-authenticated.
- Evidence: `reports/pmu-engines.md`; lab-log `补11`.

### 13. 615 stack and 620

- 615.78.08 adds a split ucodes firmware and new boot-parameter fields; the
  fields tested (magic, size, ICU, scrub, paging) are negative.
- 620.73.04 changes only FMC/GSP-RM; the FSP and GSP boot ROM are immutable
  ROM, so the 620 stack cannot change FSP behavior.
- Evidence: lab-log `补8`, `补18`.

### 14. Host-side levers (not PL3)

- UEFI variables, kexec and unsigned host modules can change the host's
  trust state but do not reach the GPU's PL3 gate.
- Evidence: `docs/kexec-unsigned-modules.md`, `docs/sb-attribute-block.md`.

### 15. FBDMA / OFA falcon DMA (2026-12-03)

- FSP `0x22 [1]` (FBDMA enable) gets no response over the MNOC management
  path on GB202/580.173.02 (`GpuRpcTimeout`).
- `0x8443c0` and the OFA falcon register `0x84412c` read `0xbadf4100`
  (blocked/unsupported); the OFA falcon cannot be initialized.
- The host-admin DMA path is closed on this card; no WPR2 access was attempted.
- Evidence: `logs/prc-sweep-2026-12-03.txt`; lab-log `补25`.

## Remaining / untested

These are the items that were on the final strategy list and never executed,
or executed only partially. None was run on the card after the final
conclusion.

| Item | Estimate | Cost | Note |
|---|---|---|---|
| C13 FSP message-parser fuzz | ~2–4% | days | Risk-gated: P(card needs power cycle) ~10–25%, coefficient ~3–10; #1442 shows COT fuzzing can leave persistent PRC/WPR2 state. Read-only PRC only; needs a sacrificial card. |
| C3 radix3 ELF/manifest structural sweep | CLOSED(−) | `e_phoff`, manifest offset and manifest size all auth-first (`0xaff` info 0xb); structural pre-auth parsing falsified. |
| WprMeta crash queue PA | CLOSED(−) | FMC error `0x824`; crash queue 0x1000 B all zero at error; FMC does not write it. |
| `gspRmDescOffset` page-crossing | CLOSED(−) | tested | Unaligned (`+0x4`, `+0x100`, `+0xf00`) and page-crossing (`+0xf80`, two-page allocation) offsets all boot; no alignment or crossing check. |
| COT `frtsSysmemSize` | PARTIAL | `size=0x200000` with `offset=0` accepted/ignored; valid-offset path untested; 3–5% dropped. |
| `sizeOfBootloader` boundary | MAPPED(−) | tested | 4 KiB-aligned values ≤179 MiB reach auth (`0xaff`); ≥179.5 MiB draw `0x836` pre-auth; boundary in (`0xB300000`, `0xB380000`). Address dependence untested (low value). |
| SR radix3 PTE tampering | PARTIAL | Pre-save swap accepted; post-save swap rejected with FMC `0xa73`; simple redirect closed. |
| FBDMA (`0x22`) + OFA DMA | — | tested | 2026-12-03: `0x22` times out; `0x8443c0`/`0x84412c` read `0xbadf4100`; closed. |
| PRC/MNOC knob surface | 1–3% | write untested | Reads work on GB202 (0–43 answer; 44–47 `0x1e3`); no rate knob; writes are persistent-state risk. |
| INFOROM `0x17` | READ-ONLY DONE | tested | Reads work (BRD/OBD/OEM/IMG/RPR; ≤0x1000/read; offset ignored); IMG is the InfoROM image version + a devinit-like blob, not a Blackwell code path; writes = persistent PRC state, excluded. |
| 620 flags / SEC2 side-load | 1–3% | days | PL2. |
| UEFI variables | 2–4% | 1 day | Host side; does not reach FEAT. |

The honest overall estimate at closure: no reachable software path to a FEAT
write; the direct-PL3 lotteries above are single-digit percent each, and C13
additionally requires a sacrificial card or a power-cycle window.

## Conclusion

**No reachable software surface yields a PL3 write to FEAT_OVR_PLM/SS.** The
gate is enforced by the FSP/fused-key chain, by FMC parser bounds, and by the
WPR2/EMEM/DMA firewalls. The remaining experiments are low-probability
parser-fuzz surfaces, not a hidden functional path.

## Supplementary conclusion (2026-12-03)

The cheap direct-PL3 candidates are now closed: C3 structural pre-auth parsing
is falsified for the tested fields (`0xaff`), the simple SR post-save PTE
redirect returns `0xa73`, the FMC crash queue is not populated, and FBDMA/OFA
is unsupported. Remaining: C13 (risk-gated), a pre-save controlled-page SR
variant (low value), 620 FMC ABI (low), and the 615 devinit override
(open-driver stub; ~1–2%). The last two descriptor probes are now mapped:
`gspRmDescOffset` accepts unaligned and page-crossing addresses, and the
`sizeOfBootloader` limit on this stack is ≈179.5 MiB (`0x836`), not 256 MiB.
