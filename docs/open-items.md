# Open items

These are the surfaces that were on the final strategy list but **were not
executed**, or only partially executed, before the project was closed on
2026-12-03. They are recorded here so the negative result is not overstated:
the closure covers the tested surfaces, not these.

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

**Risk.** VM-only; the failure class is the same as the WprMeta matrix
(clean `0xaff`/`0xb`, retries, `vmup` between runs). No FSP service is sent,
so the C13-class wedging risk does not apply. One boot per field, ~2–3 minutes
each.

**Where to start.** The 580 `.fwimage` plaintext module ELFs are at file
offsets reported in the lab log (`.fwimage` at 0x40; module ELFs at 0x177040,
0x195040, 0x11c0040, 0x12db040; `rm.elf` at 0x1a1040). The 595 package has
the same modules at different offsets (see `reports/sec-parsers.md` §C3).

## C13 — FSP message-parser fuzz (~2–4%)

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

## WprMeta crash queue PA (2–4%)

`GspFwWprMeta.sysmemAddrOfCrashReportQueue` (and its size) is host-set. Point
it at a controlled host buffer, trigger an FMC/GSP-RM error, and read back the
crash report. Possible outcomes: FMC crash state/leak (including a fault PC
that helps the C3 sweep) or an unvalidated GPU→host write primitive. It is
not a FEAT path by itself: the FMC's DMA targets sysmem, not the register
aperture.

## `gspRmDescOffset` page crossing (1–3%)

`gspRmDescSize` is checked to be exactly 0x100, but the offset was never
varied. Put the 0x100-byte descriptor at `page_end - 0x80` (and other
unaligned/page-crossing values) and see whether the FMC's read is a copy with
a size bound, a per-field read, or a page-crossing DMA. Cheap.

## COT `frtsSysmemSize` (3–5%)

Prior work varied only the vidmem FRTS size; the sysmem side was forced on
with a fixed 1 MiB allocation, and the FSP was observed writing the vBIOS/GFWI
image there. Vary the host-set size and pointer, alone and combined with
`bInstInSysMode=1`, and watch for FMC staging of GSP images into
host-readable sysmem. The observed consumer of the image was at most GSP-RM
(PL2), so the expected value is limited.

## Lower-value residuals

- `sizeOfBootloader` 16–256 MiB boundary (prior art saw 0x836 near the
  boundary; our matrix only tried 0x100000 → `0xb`).
- SR free-chunk smuggling: free heap chunks are excluded from the SRMeta
  HMAC; if the FMC restore consumes them, it is an integrity bypass. Likely
  PL2-bound.
- 620 `flags` / `SEC2_UCODE_SIDE_LOAD`: PL2 (1–3%).
- Host UEFI variables: host side, does not reach FEAT (2–4%).

## What would change the conclusion

- A structural ELF/manifest mutation that faults before `0xaff` → C3 becomes
  a concrete PL3 parser bug hunt.
- A crash-queue report that leaks FMC text/state → static analysis of the
  FMC becomes possible.
- A clean FSP parser crash that is recoverable with FLR + reload → C13 can be
  fuzzed without a power cycle.
- Any new error code from `gspRmDescOffset` / `frtsSysmemSize` → map that
  parser branch before running more variants.
