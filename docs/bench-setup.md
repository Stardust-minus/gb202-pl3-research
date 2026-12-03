# Bench setup

The bench was a single rented RTX 5090 (GB202, `10de:2b85`) passed through to
a KVM guest. Host Secure Boot does not matter inside the guest, so the guest
could load self-built, unsigned open-gpu-kernel-modules. This bypasses the
host driver-signing requirement without touching the GPU's own secure boot.

## Host

- Motherboard: MSI MAG B850M MORTAR WIFI (MS-7E61), BIOS 1.A60, AMD platform.
- GPU functions: `0000:01:00.0` (`10de:2b85`, GB202) and `0000:01:00.1`
  (`10de:22e8`, HDA).
- No BMC/IPMI, no PCIe slot power control, no `/sys/bus/pci/slots`, and the
  GPU has no `_PR3`; `reset_method` is `flr`.
- S5 cuts GPU 12V (a full power cycle would clear FSP state), but there is no
  reliable remote wake: RTC wakealarm is writable and WOL is supported, but
  the bench has no LAN-side magic-packet sender and the BIOS RTC setting is
  unknown. The bench therefore had to be recoverable **without** a power
  cycle; in practice a host FLR plus a stock driver load was enough, and one
  deeper BAR0-dead state needed a remove + rescan (below).
- GPU bound to `vfio-pci`
  (`modprobe vfio-pci ids=10de:2b85,10de:22e8`); QEMU is started by
  `harness/host/vmup.sh`.

## Guest

- Ubuntu (noble), kernel `6.8.0-147-generic`, `lockdown=none`.
- Host share: 9p tag `hostnv`, mounted at `/mnt/hostnv`.
  ```
  sudo mount -t 9p -o trans=virtio,version=9p2000.L hostnv /mnt/hostnv
  ```
- Source trees: `/root/src580` (580.173.02), `/root/src595` (595.99.02),
  `/root/src615` (615.78.08).
- Firmware: `/lib/firmware/nvidia/{580.173.02,595.99.02,615.78.08}/`.
- The `gsp_ga10x.bin` files are ELF64 wrappers; `.fwimage` holds the plaintext
  RISC-V stage ELFs and `rm.elf`. 595's file is 72,873,968 B; 615's is
  27,043,992 B; 620's is 18,278,552 B.
- 615/620 use the split `ucodes_ga10x.bin` / `ucodes_tu10x.bin` firmware;
  580/595 use `gsp_ga10x.bin` / `gsp_tu10x.bin`.
- `nvidia.ko` is built in the guest from the matching open source tree. The
  580 stack contains a 570-generation FMC (code `0x25800`, data `0xe800`);
  595 contains `0x37000`; the 580 stack still boots on GB202.

## Build

```
sudo touch /root/srcXXX/...   # after patching
sudo make -C /root/srcXXX modules -j8
```

Pitfalls seen:

- An incremental Kbuild rebuild can truncate `kernel-open/nvidia.ko` to 0
  bytes. Delete `kernel-open/{nvidia.ko,nvidia.o,nvidia.mod.o,nvidia.mod.c,.nvidia.*.cmd}`
  and relink. A truncation shows up as `insmod` `EINVAL` because the kernel
  finds no vermagic.
- A fresh guest may lack `ecdh_generic` / `ecc`; load them before `insmod`
  (`modprobe ecdh_generic; modprobe ecc`).
- `sudo sync` before killing QEMU.

## Runtime harness

- `harness/guest/gpuopen.c` opens `/dev/nvidia0` and holds it open; the GSP
  boot happens on open, not on `insmod`.
- Registry keys are passed via
  `NVreg_RegistryDwords="..."` as a semicolon-separated list.
  Examples:
  - WprMeta/ACR matrix: `BF16WprCase`, `BF16WprValLo`, `BF16WprValHi`,
    `BF16WprOnce`.
  - FMC container race: `BF16FmcRaceOn`, `BF16FmcRaceOff`, `BF16FmcRaceUs`,
    `BF16FmcRaceSweep`, `BF16FmcRaceMask`, `BF16FmcRaceRevertUs`.
  - FRTS sysmem probes: `BF16FrtsSys`, `BF16DumpFrts`.
  - 615 boot-parameter ABI: `BF16FmcCase`, `BF16FmcVal`.
- `harness/guest/wprrun580.sh` runs one WprMeta case end-to-end; the C20 scan
  uses `harness/host/c20run.sh` (FLR + vmup) and
  `harness/guest/c20run580.sh`.

## Recovery

A failed boot may leave WPR2 armed; a subsequent guest-side `rmmod`/`insmod`
can fail with `_kgspBootGspRm: unexpected WPR2 already up`. The reliable
sequence is:

```
# on the host
kill $(cat /root/vm/qemu.pid)
echo 0000:01:00.0 > /sys/bus/pci/drivers/vfio-pci/unbind
echo 1 > /sys/bus/pci/devices/0000:01:00.0/reset
sh /root/vm/vmup.sh

# in the guest
sudo mount -t 9p -o trans=virtio,version=9p2000.L hostnv /mnt/hostnv
sudo sh /mnt/hostnv/wprrun580.sh 0 0x0 0x0 stock 0
```

The stock boot (empty registry, stock firmware) recovers even after the FSP
was left in a COT-failure state; the "needs a power cycle" conclusion from
the FRTS work was a configuration self-inflicted state, not a GPU wedge.

### Recovering a BAR0-dead card without a power cycle

One state went past the FLR + stock-boot recovery: every BAR0 read returned
`0xbad0ac00` (SYS PRI poison, `(val & 0xfff00000) == 0xbad00000`) or 0, the
driver probe failed with "does not include the required GPU System
Processor", and function-level resets did not help. The host is in lockdown,
so `setpci` and `resource0` are unavailable; the state was diagnosed with a
direct VFIO BAR0 mapping.

The recovery that worked, all on the host:

1. Unbind and remove both GPU functions:
   `echo 1 > /sys/bus/pci/devices/0000:01:00.0/remove` (and `.1`).
2. Clear the root port's driver override and rebind its driver:
   `echo "" > /sys/bus/pci/devices/0000:00:01.1/driver_override`;
   `echo 0000:00:01.1 > /sys/bus/pci/drivers/pcieport/bind`.
3. Rescan: `echo 1 > /sys/bus/pci/rescan`. The kernel re-enumerates the GPU
   and re-programs its BARs.

After this, BAR0 reads return real values again (`PMC_BOOT_0=0x1b2000a1`,
`FEAT_OVR_PLM=0x80842bcf`, `FSP ready=0x11`) and a stock guest boot works.
A secondary bus reset alone is not enough: the kernel's post-reset config
restore can leave BAR0 unprogrammed, and VFIO config writes only touch a
virtual config space, so the full remove + rescan is what restores the BAR.

Mitigation used after this: before killing QEMU, run
`sudo pkill -f /root/gpuopen; sudo rmmod nvidia` in the guest so the GSP-RM
unloads cleanly.

## What the guest cannot do

- Read WPR2 (`0xBAD0AC00`), EMEM channel 4 (`0xBADF5720`/`0xBADF5723`), the
  PFALCON2 register block (`0xBADF5040`), or the PMU block.
- Read the FSP's IMEM/DMEM or the FMC's plaintext code.
- Write FEAT_OVR_PLM/SS from PL0 or PL2.

The host-side paths below `<bench-host>` are examples; `<host-port>`,
`<vm-port>` and `<vm-key>` are placeholders in the scripts.
