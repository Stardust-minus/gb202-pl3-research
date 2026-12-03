# Tools

Supporting code for the experiments. None of this is a turnkey exploit; it is
the instrument set used to probe the boot chain and the FSP from a VFIO guest.

## driver-patches/

The canonical record of the guest driver modifications:

- `580-gsp.patch`, `580-fsp.patch` — kernel_gsp_gh100.c / kern_fsp_gh100.c
  modifications for 580.173.02 (BF16 Wpr harness, race harness, COT injection).
- `595-gsp.patch`, `595-fsp.patch` — 595.99.02 (FRTS probes/dumps, COT vary).
- `615-gsp.patch` — 615.78.08 (boot-parameter harness).

The `apply/` directory contains the historical patch scripts used to
insert/extend those harnesses. Some assume an already-patched tree; the
`.patch` files are the authoritative state. See `driver-patches/README.md`.

## probes/

Small C programs run in the guest (or host) against the GPU:

| File | Purpose |
|---|---|
| `fspcmd.c` | Userspace `resource0` mmap; FSP EMEM queue modes: regs, drain, caps, send `<type> <dwords...>`, smb |
| `fspch.c`, `fsplog.c` | FSP channel/drain and DMEM-log probes |
| `mctp_layout.c` | MCTP/SEID framing layout checks |
| `hostbar.c` | Host BAR access timing/serialization helper |
| `flrwatch.c` | Watches FLR effects on the device |
| `i2cprobe.c` | I2C/DDC probes |
| `bar0read.c`, `bar0rw.c`, `bar1.c` | Guest BAR0/BAR1 read/write helpers |
| `capg.c` | Capability/register dump helper |
| `efiset.c` | UEFI variable setter (host side) |
| `nosig.c`, `fx.c`, `ok.c` | Signature/module test helpers |

## analysis/

Offline parsers and helpers:

- `analyze_frts.py`, `mksec.py`, `scan_fmc595.py` — firmware/section parsing.
- `sigsec_parse.py` — signature section parsing.
- `kcore_read.py` — read kernel memory via `/proc/kcore` for host-side dumps.
- `sec2_read.py`, `sec2_reset.py` — SEC2 read/reset probes.
- `apply_gsp.py`, `apply_instr.py`, `apply_sig.py`, `fw_patch.py`,
  `gen20.py`, `ovr.py` — early firmware/signature experiments (host side).

## experiments/frts/

Archived early variants of the FRTS sysmem tamper/patch experiments
(2026-12-03). These are kept for the record only. Several are unsafe; the
`skip-clear` lineage caused a host use-after-free and GPF. Do not run them on
hardware you cannot lose. The final, better-instrumented versions are in
`driver-patches/apply/patch595_*.py`.

## Safety

Writing GPU registers or BAR0 windows can hang the device, corrupt the host,
or damage the card. The harnesses were run only inside a disposable VM with a
host FLR recovery path. The FRTS `skip-clear` variant is explicitly unsafe.
