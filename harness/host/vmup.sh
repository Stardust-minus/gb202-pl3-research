#!/bin/bash
# Restart the RTX 5090 VFIO guest on <bench-host>. Run on the host.
# Best-effort: ask the guest to sync its page cache before we kill qemu.
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=3 \
    -i <vm-key> -p <vm-port> ubuntu@127.0.0.1 'sync; sudo sync' >/dev/null 2>&1
if [ -f /root/vm/qemu.pid ]; then
  pid=$(cat /root/vm/qemu.pid)
  kill "$pid" 2>/dev/null
  sleep 2
  kill -9 "$pid" 2>/dev/null
fi
sleep 1
modprobe vfio-pci ids=10de:2b85,10de:2e8
for fn in 0000:01:00.0 0000:01:00.1; do
  drv=$(readlink -f /sys/bus/pci/devices/$fn/driver 2>/dev/null)
  if [ -n "$drv" ] && [ "$(basename "$drv")" != "vfio-pci" ]; then
    echo "$fn" > /sys/bus/pci/devices/$fn/driver/unbind 2>/dev/null
  fi
  if [ ! -e /sys/bus/pci/devices/$fn/driver ]; then
    echo vfio-pci > /sys/bus/pci/devices/$fn/driver_override 2>/dev/null
    echo "$fn" > /sys/bus/pci/drivers/vfio-pci/bind 2>/dev/null
  fi
done
if [ -f /root/vm/serial.log ]; then
  cp /root/vm/serial.log /root/vm/serial.prev.log
fi
rm -f /root/vm/serial.log
qemu-system-x86_64 -machine q35,accel=kvm -cpu host -m 16G -smp 8 \
 -drive file=/root/vm/disk.qcow2,if=virtio,format=qcow2 \
 -drive file=/root/vm/seed.iso,if=virtio,format=raw \
 -device vfio-pci,host=0000:01:00.0 \
 -device vfio-pci,host=0000:01:00.1 \
 -netdev user,id=n0,hostfwd=tcp:127.0.0.1<vm-port>-:22 \
 -device virtio-net-pci,netdev=n0 \
 -virtfs local,path=/root/nv,mount_tag=hostnv,security_model=passthrough \
 -display none -serial file:/root/vm/serial.log -daemonize -pidfile /root/vm/qemu.pid
for i in $(seq 1 60); do
  sleep 2
  if ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=3 \
       -i <vm-key> -p <vm-port> ubuntu@127.0.0.1 true 2>/dev/null; then
    echo GUEST_UP
    exit 0
  fi
done
echo GUEST_TIMEOUT
exit 1
