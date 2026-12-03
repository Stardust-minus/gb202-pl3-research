#!/bin/bash
# Host-side clean GPU/VM boot without loading any guest driver.
SSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=8 -i <vm-key> -p <vm-port> ubuntu@127.0.0.1"
$SSH 'sync; sudo sync' >/dev/null 2>&1
pid=$(cat /root/vm/qemu.pid 2>/dev/null)
if [ -n "$pid" ]; then kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; fi
echo 0000:01:00.0 > /sys/bus/pci/drivers/vfio-pci/unbind 2>/dev/null
echo 1 > /sys/bus/pci/devices/0000:01:00.0/reset 2>/dev/null
sleep 1
sh /root/vm/vmup.sh >/dev/null 2>&1
for i in $(seq 1 30); do $SSH true 2>/dev/null && break; sleep 2; done
$SSH 'sudo mount -t 9p -o trans=virtio,version=9p2000.L hostnv /mnt/hostnv 2>/dev/null; true'
echo CLEANBOOT_READY
