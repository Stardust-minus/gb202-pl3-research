# Logs

Selected dmesg captures from the guest, grouped by experiment. The runners
that produced them are in `harness/`; the analysis is in `docs/lab-log.md`.

## frts/

FRTS sysmem image discovery and tamper attempts:

- `dmesg_b595probe.log` — clean run: GFWI magic appears ~22 ms after the boot
  args; vBIOS version byte `0x56`; GSP-RM ready later; no FSP error.
- `dmesg_b595stock.log` — stock recovery after the dirty-state episodes.
- `dmesg_b595frtsmap.log`, `frtsys`, `frtsdiag`, `frts0`, `frts0b`, `frtsu` —
  sysmem FRTS mapping/size/diagnostic variants.
- `dmesg_b595skip.log`, `dmesg_b595delay.log`, `dmesg_b595multi.log` —
  tamper/delay/multi-probe runs. The delay run shows the host GPF from the
  `skip-clear` UAF; treat these as evidence, not as a working procedure.

The ~257 KiB `b595clean`/`b595status`/`b595tamper` logs are omitted: they are
mostly repeated `0xBADF4100` NVRM spam from the dirty state; the lab log
`补20`/`补21` summarizes them.

## wpr580/

580 WprMeta/ACR matrix runs: `dmesg_wpr580_c0stock.log` (stock),
`c0rec` (recovered stock), and cases 1–28. Case-to-field mapping is in
`docs/lab-log.md` `补23` (e.g. case 20 = `gspRmDescSize=0x2000`; case 8 =
`sizeOfBootloader`; case 12 = bootloader manifest; case 13 = signature
pointer; case 15 = radix3 pointer; case 16 = radix3 size). Cases 26–28 and the
first case-20 run are polluted by the WPR2-up dirty state; the clean re-runs
are included. `dmesg_cot8a.log` is the 2026-12-03 COT `frtsSysmemSize`
override (`0x200000` with offset 0; accepted, GSP-RM `P63`).

## 595/

595.99.02 native matrix case logs (`c13`, `c14`, `c16`, `c18`, `c19_2_0`,
`c20`, `c20_0x108_0`, `c21_0x4000000_0`, `c22_0x4000000_0`, `c23`, `c24`) and
the `pmuReservedSize` variants (`c29v0*`). The 595 runner uses the same
`BF16WprCase`/`BF16WprValLo`/`BF16WprValHi` keys as 580. The 2026-12-03
SR/C3 probes are `dmesg_srpte1.log` (pre-save PTE swap, resume succeeds),
`dmesg_srres2.log` (resume print-only control), `dmesg_srres1.log`
(resume-time swap, FMC `0xa73`), `dmesg_flip1.log` (`rm.elf` byte flip,
`0xaff`), `dmesg_phoff80.log` (`e_phoff` mutation, `0xaff`),
`dmesg_c3_mf1.log` (manifest `rm.elf` offset mutation, `0xaff`),
`dmesg_c3_mf2.log` (manifest `rm.elf` size mutation, `0xaff`) and
`dmesg_crashq1.log` (FMC error `0x824`; crash queue dump all zero). The
descriptor probes are `dmesg_c30_0x100_0.log`, `dmesg_c30_0xf00_0.log`,
`dmesg_c30_0xf80_0.log`, `dmesg_c30_0x4_0.log` (all boot) and the
`sizeOfBootloader` sweep `dmesg_c8_0x*.log` +
`bootloader-size-sweep-2026-12-03.txt` (boundary between 179 and 179.5 MiB).

## 615/

615.78.08 boot-parameter ABI runs: baseline, `bIcuEnabled=1`, `magic=0`,
`size=0xFFFF`, `gspRmDescSize=0x2000`, and the DMEM/CMS2 dump/healthy-dump
attempts.

## c20/

The clean-state C20 scan: `dmesg_c20_c20d30.log` is the 30 ms flip before the
FSP COT response (hash failure), `dmesg_c20_c20d150.log` is a flip after the
response (clean `P63` boot).

## prc/

- `prc-sweep-2026-12-03.txt` — NVIDIA gpu-admin-tools PRC knob sweep over
  FSP MNOC on GB202/580.173.02 (clean boot), plus the FBDMA/OFA negative
  result (`0x22` timeout; `0x8443c0`/`0x84412c` = `0xbadf4100`).
- `prc-sweep-full-2026-12-03.txt` — C13-lite full 16-bit PRC knob-ID read
  sweep on GB202/595 (pre-driver): 0–43 valid, 44–65535 `0x1e3`; no hidden
  knob.
- `inforom-read-2026-12-03.txt` — C13-lite read-only InfoROM tag probe
  (BRD/OBD/OEM/IMG/RPR readable; `0x9f` absent tags; offset ignored; IMG
  version/devinit-like blob; no write sent).

## misc/

Early probe logs (`dmesg_fsp1`, `dmesg_c0clean`, `dmesg_c0`, `dmesg_c0_0_0`).
