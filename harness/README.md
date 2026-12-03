# Harness

Scripts are grouped by where they ran. Paths are the bench's; fill in the
placeholders (`<bench-host>`, `<host-port>`, `<vm-key>`, `<vm-port>`) before
use.

## host/

- `vmup.sh` — start QEMU with the GB202 (and its HDA function) as VFIO
  devices.
- `c20run.sh` — one C20 scan point: sync guest, kill QEMU, unbind vfio, FLR,
  `vmup.sh`, wait for guest SSH, mount 9p, run `guest/c20run580.sh`.
- `cleanboot.sh` — the same recovery sequence without loading a guest
  driver (stock boot).
- `run595dump.sh`, `run615.sh`, `run615healthy.sh`, `runcase.sh` — the same
  FLR + vmup + guest-command pattern for the 595/615 cases.
- `setvar.sh`, `b2.sh`, `runboot.sh` — early host-side experiments from
  before the VFIO guest bench (module signing, firmware/signature variants).

The host scripts assume the GPU is `0000:01:00.0`, the QEMU pid is in
`/root/vm/qemu.pid`, and the VM launcher is `/root/vm/vmup.sh`.

## guest/

- `gpuopen.c` — open `/dev/nvidia0` and hold it; the GSP boot happens on open.
- `exp595.sh` — boot the 595.99.02 stack with the registry dwords in
  `/root/reg.txt`.
- `wprrun580.sh` — one WprMeta/ACR case:
  `wprrun580.sh <case> <lohex> <hihex> <tag> [once]`.
- `c20run580.sh` — one FMC container race point:
  `c20run580.sh <off> <us> <sweep> <mask> <rev> <tag>`.
- `build595.sh`, `build615.sh` — guest `make modules`.
- `run_guest_595dump.sh`, `run_guest_615.sh` — guest halves of the host
  runners.
- `exp7.sh`, `expm.sh`, `fwrun.sh` — early guest-side experiments.

## Flow

```
# host
sh harness/host/cleanboot.sh          # or c20run.sh / run595dump.sh
# guest (via 9p)
sudo sh /mnt/hostnv/wprrun580.sh 0 0x0 0x0 stock 0
```

The guest-side scripts expect the source trees at `/root/src580`,
`/root/src595`, `/root/src615` and the 9p mount at `/mnt/hostnv`.
