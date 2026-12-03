# Open items

These are the surfaces that were on the final strategy list but **were not
executed**, or only partially executed, before the project was closed on
2026-12-03. They are recorded here so the negative result is not overstated:
the closure covers the tested surfaces, not these.

## 2026-12-03 supplementary pass

A second pass over public sources — NVIDIA's `gpu-admin-tools`, the nova-core
FSP/PRC documentation, and the November 2026 issue tracker — found three
host-reachable FSP surfaces that the production driver never uses, and
narrowed the earlier SR closure. None is known to reach FEAT; they are recorded
here so the negative result is not overstated.

### SR radix3 page table (supersedes the "SR free-chunk" framing)

`GspFwSRMeta.internal[32]` carries an HMAC over the descriptor plus
`wprMetaHash`, `heapFreeListHash`, and `dataHash` (free heap chunks are
excluded). The descriptor's `sysmemAddrOfSuspendResumeData` and size are
covered, but the **radix3 page table contents are host-built plaintext in
unprotected sysmem and are not hashed**. On resume the FMC consumes both; a
PTE redirection therefore does not invalidate the descriptor HMAC. The
restore path's ceiling depends on whether the FMC or GSP-RM performs the
write: FMC → PL3 (a possible code-injection target in WPR2), GSP-RM → PL2.
This replaces the earlier "SR free-chunk smuggling" item, which only covered
the dataHash exclusion.

Experiment result (2026-12-03, 595.99.02). A PTE swap made **before** the GSP
save is accepted: the resume completes (`target=2`, `PM: suspend exit`), which
shows the page table is host-modifiable and the descriptor HMAC does not
reject a self-consistent permutation. A swap made **after** the save, in the
SR-resume boot-args path, is rejected by the FMC with **`error code=0xa73,
additional info=0`** (`gpuPowerManagementResume: GSP boot failed at resume
(bootMode 0x1): 0x55`); the guest survives. The simple post-save PTE redirect
is therefore closed. The only remaining variant is a pre-save redirect of a
page whose plaintext the host controls, so the GSP saves through the modified
mapping; it needs control of a saved GSP page plus the SR encryption/IV
semantics, and is low value. See lab-log `补26`.

### FBDMA (`NVDM 0x22`) + OFA falcon DMA

`gpu-admin-tools` sends FSP `0x22 [1]` to enable frame-buffer DMA on
Hopper/Blackwell, then uses the OFA falcon at `0x844100` to read/write
frame-buffer physical memory. On Hopper+ the transport is MNOC port 0 at
`0x8f1e00` (4,160-byte packets), not the driver's EMEM channel. The support
check reads `0x8443c0` (`0xbadf` high half = unsupported). The primitive is a
host DMA to vidmem; if the WPR2 firewall does not block the OFA client, it
could read FMC plaintext or patch the loaded FMC/GSP-RM image. A read of a
non-sensitive vidmem page is the falsifier; a WPR2 read can trigger a security
fault and must be treated as medium risk.

**Result (2026-12-03).** Closed on GB202/580.173.02: `0x22 [1]` times out,
`0x8443c0` and `0x84412c` read `0xbadf4100`, and `OfaFalcon` fails at its
HWCFG read. No WPR2 access was attempted.

### PRC (`NVDM 0x13`) over MNOC and the BAR0 firewall

The nova-core docs define PRC as FSP knobs; `gpu-admin-tools` implements the
wire format: MNOC port 0, NVDM `0x13`, read sub-command `0x0c`, write `0x0d`,
flags at bits 8/9, knob ID at bits 16+, response value in the low 16 bits. The
knob set is CC/PCIe configuration — `CCD/CCM` (6/8), `BAR0_DECOUPLER` (10),
`PPCIE` (45), `CECA` (47), vGPU mode (41) — **no rate or feature knob**.
Blackwell's `--query-bar0-firewall-mode` reads `0x590` bit 2; the setter
writes knob 10. Issue #1442 reports PRC answering on a retail 5090 (knobs 6/8
written, state surviving cleanup and a power cycle, stale WPR2), but shuttie
issue #5 notes the 595 driver never sends PRC; it is a single private-harness
data point. Read-only knob enumeration is the safe first step; knob writes and
CC mode are persistent-state risks on the rented card.

**Result (2026-12-03).** PRC over MNOC works on GB202/580.173.02, both with
the driver loaded and pre-driver. Knobs 0–43 answer; 44–47 (`PPCIE`, `CECA`)
return `0x1e3`. Values: `CCM/CCD=0`, `BAR0_DECOUPLER=0`, `ALLOW_INB` knobs
5/7/9/35 = 1, `FORCE_RESET_COUPLING=1`, knob 41 = 1. The knob set has no
rate/feature knob; writes were not attempted.

### INFOROM (`NVDM 0x17`)

`gpu-admin-tools` uses a different framing than our earlier probes: subtype
`0x03` read / `0x04` write / `0x05` recreate, `0xFF`, a 3-byte object name,
size, and offset. Our earlier `0xc2` may have been a format/object error.
InfoROM is a persistent configuration store; read-only enumeration is safe,
writes are a bricking risk and have no known FEAT path.

**Result (2026-12-03).** Read-only works with that framing: BRD, OBD, OEM,
IMG and RPR answer; the other known tags return `0x9f` and ROM `0x10f`.
Reads are capped at 0x1000 bytes (MNOC packet) and the offset field is
ignored. IMG carries the card's InfoROM image version (`G005.0000.98.01`)
plus a devinit-like blob; Blackwell has no devinit stage and the live
InfoROM role is persistent PRC storage, so this is not a PL3 code path. No
write or recreate command was sent; the write path is the same
persistent-state risk class as PRC knob writes (see lab-log `补27`).

### Public-state corrections (2026-11-28)

- Prod/debug FMC collapse is family- and version-gated: GB202 at 595.x differs
  by 286,078 bytes; only 615/620 collapse. The debug ciphertext is not a
  shortcut.
- The 595 driver never sends PRC; the retail reply is #1442's private harness.
- PMU `PMU_RISCV_EB` is Light Secure (PL2), signed, and fully encrypted; the
  FEAT gate remains PL3-only.

## C3 — radix3 ELF/manifest structural sweep (4–7%)

**Why it is interesting.** The GSP-RM radix3 image is built by the host from
the plaintext `.fwimage` bytes of `gsp_ga10x.bin`. Its ELF headers, program
headers, section headers and libos manifest are plaintext in sysmem. The
FMC/booter must locate the loadable segments and the entry point. Prior work
established that the *encrypted* GspRmBoot image is not manifest-parsed before
auth, and the radix3 byte-flip TOCTOU showed the executed copy is made before
the host can flip bytes. But nobody varied the **structure** of the plaintext
GSP-RM ELF before authentication: `e_phoff`, `e_phnum`, `e_phentsize`,
`e_shoff`, `e_shnum`, `e_entry`, `p_type`, `p_offset`, `p_filesz`, `p_memsz`,
`p_vaddr/p_paddr`, and the manifest module counts/name-table offsets/sizes.

**Hypothesis.** If the bootloader parses any of these to size its copy or to
find modules before verifying, a large `p_memsz` / `p_offset` / `p_filesz` is
a memory-safety bug in the PL3 bootloader, fed by a plaintext host-built
image.

**Experiment.** Patch one structural field at a time in the firmware file
(`/lib/firmware/nvidia/580.173.02/gsp_ga10x.bin`, or the 595 file), boot with
stock COT/signature/WprMeta, and record:

- the FMC error code and partition/info;
- the time from COT send to the fatal error;
- whether the failure precedes the ~136 ms hash read measured for the radix3
  image;
- whether the failure mode is a clean `0xaff` (every structural field behaves
  like a byte flip) or something earlier/different (a pre-auth parser path).

**Falsification.** Every mutation returns `0xaff` at the same latency as a
byte flip; the bootloader hashes the whole image before touching the ELF
structure.

**Result (2026-12-03, 595.99.02).** A byte flip in `rm.elf` code (file
`0x190040`) gives `0xaff` info `0xb`; changing `e_phoff` (file `0x18f060`,
`0x40` → `0x80`) gives the **same** `0xaff` info `0xb` at the same ~0.27 s
after boot-params. The manifest `rm.elf` offset (`0x6d5f0`, `0x122000` →
`0x123000`) and size (`0x6d5f8`, `0xdcd000` → `0x1000000`) also give the
same `0xaff` info `0xb`. The GSP-RM image is authenticated before the ELF
header or manifest is used; the structural pre-auth hypothesis is falsified
for every field tested. The only pre-auth fields are the WprMeta radix3
pointer/size, already tested (`0x83e`/`0x9e`). C3 is effectively closed for
structural pre-auth parsing.

**Risk.** VM-only; the failure class is the same as the WprMeta matrix
(clean `0xaff`/`0xb`, retries, `vmup` between runs). No FSP service is sent,
so the C13-class wedging risk does not apply. One boot per field, ~2–3 minutes
each.

**Where to start.** The 580 `.fwimage` plaintext module ELFs are at file
offsets reported in the lab log (`.fwimage` at 0x40; module ELFs at 0x177040,
0x195040, 0x11c0040, 0x12db040; `rm.elf` at 0x1a1040). The 595 package has
the same modules at different offsets (see `reports/sec-parsers.md` §C3).

## C13 — FSP message-parser fuzz (~2–4%; risk-gated)

**Why it is interesting.** The host controls the TX length and most of the
EMEM payload; the FSP is the most privileged software in the chain and parses
messages at runtime. A parser bug there is a direct PL3 code-execution path.

**Why it was not run.** A malformed message can hang the FSP or leave the
message queues in a state that a host FLR and a driver reload do not clear.
The bench had no power-cycle fallback (no BMC/IPMI; S5 cuts GPU 12V but there
is no reliable remote wake). The prior-art notes also mark this as "needs a
sacrificial card".

**If a sacrificial card or a power-cycle window becomes available:** start
with bounded, well-formed-but-edge-case messages (CAPS subcommands, INFOROM
tags, ROMREAD ranges, MCTP/SEID variants), one message per boot, and a
recovery loop. Do not send FW_UPDATE/HULK payloads to a card you cannot lose.

**Risk coefficient (2026-12-03).** On the only card the expected value is
negative. For an aggressive FSP campaign (transport lengths, COT/PRC/INFOROM
edge cases), P(useful PL3 finding) is ~2–4%, while P(a state that needs a
power cycle) is ~10–25%; the coefficient P(harm)/P(success) is roughly 3–10.
Issue #1442 is the precedent: a COT version/size series left PRC silent and a
stale WPR2 state that survived a power cycle. Read-only PRC knob enumeration
is the safe subset (already done); malformed lengths and PRC knob writes are
not. FW_UPDATE/HULK/fuses/flash and persistent PRC/CC knobs are excluded.
The safer fuzz target is the FMC/C3 field sweep (VM-only, boot failures, no
FSP persistent state), with P(success) ~3–6% and P(harm) ~2–5%; even there,
run one field per boot with a recovery loop. A sacrificial card or a remote
power-cycle path changes the C13 calculus and is a prerequisite for a real
campaign.

## WprMeta crash queue PA (2–4%)

`GspFwWprMeta.sysmemAddrOfCrashReportQueue` (and its size) is host-set. Point
it at a controlled host buffer, trigger an FMC/GSP-RM error, and read back the
crash report. Possible outcomes: FMC crash state/leak (including a fault PC
that helps the C3 sweep) or an unvalidated GPU→host write primitive. It is
not a FEAT path by itself: the FMC's DMA targets sysmem, not the register
aperture.

**Result (2026-12-03, 595.99.02).** Triggering an FMC error
(`gspRmDescSize=0x2000`, error `0x824`) with the driver's crashcat queue
(0x1000 B) shows the queue **all zero** at the error print; the FMC does not
populate it. The GSP-RM crashcat queue is separate (PL2). The FMC
state/fault-PC leak is negative; the unvalidated-write variant remains
untested but is not a FEAT path.

## `gspRmDescOffset` page crossing (CLOSED, −)

`gspRmDescSize` is checked to be exactly 0x100, but the offset was never
varied. Put the 0x100-byte descriptor at `page_end - 0x80` (and other
unaligned/page-crossing values) and see whether the FMC's read is a copy with
a size bound, a per-field read, or a page-crossing DMA. Cheap.

**Result (2026-12-03, 595.99.02).** Closed: offsets `+0x4`, `+0x100`,
`+0xf00` and `+0xf80` (crossing a 4 KiB page, with a two-page allocation so
both halves of the descriptor are host memory) all boot normally. The FMC has
no alignment requirement and handles a page-crossing descriptor address; no
new parser branch. See lab-log `补32`; logs `logs/595/dmesg_c30_*.log`.

## COT `frtsSysmemSize` (3–5%)

Prior work varied only the vidmem FRTS size; the sysmem side was forced on
with a fixed 1 MiB allocation, and the FSP was observed writing the vBIOS/GFWI
image there. Vary the host-set size and pointer, alone and combined with
`bInstInSysMode=1`, and watch for FMC staging of GSP images into
host-readable sysmem. The observed consumer of the image was at most GSP-RM
(PL2), so the expected value is limited.

**Result (2026-12-03, 580).** Setting `frtsSysmemSize=0x200000` with
`frtsSysmemOffset=0` is accepted (`SEND_DONE st=0`, GSP-RM `P63`); the FSP
ignores the size when the offset is zero, so no sysmem staging occurs. The
595 valid-offset path (`BF16FrtsSys=1`) was not re-run with a size override;
the known consumer is at most GSP-RM, so the remaining value is low.

## Lower-value residuals

- `sizeOfBootloader` boundary is now mapped on 595/GB202: 4 KiB-aligned
  values up to 179 MiB reach authentication (`0xaff` info `0xb`), 179.5 MiB
  and above draw `0x836` info `0` before authentication; the boundary is in
  (`0xB300000`, `0xB380000`) with the stock `sysmemAddrOfBootloader`. Whether
  the check is end-address-dependent is untested (low value).
- SR free-chunk smuggling: free heap chunks are excluded from the SRMeta
  HMAC; if the FMC restore consumes them, it is an integrity bypass. Likely
  PL2-bound.
- 620 `flags` / `SEC2_UCODE_SIDE_LOAD`: PL2 (1–3%).
- 615 `RMExecuteDevinitOnPmu` / `vbiosOverrideArgs`: the open 615 source's
  `gpuReadVbiosOverrideRegkeys` is a `NOT_SUPPORTED` stub and
  `vbiosOverrideArgs` has no populator, so the host-buffer path is
  unavailable in the open driver. Implementing it is 1–2 weeks and the
  devinit authentication remains; probability drops to ~1–2%.
- Host UEFI variables: host side, does not reach FEAT (2–4%).

## What would change the conclusion

- A structural ELF/manifest field outside the tested set that faults before
  `0xaff` (the tested fields are all auth-first).
- A clean FSP parser crash that is recoverable with FLR + reload → C13 can be
  fuzzed without a power cycle.
- A new error code from the valid-offset COT `frtsSysmemSize` path → map
  that parser branch before running more variants.
