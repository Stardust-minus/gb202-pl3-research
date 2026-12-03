#!/bin/bash
C="$1"; LO="$2"; HI="${3:-0}"; TAG="c${C}_${LO}_${HI}"
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=5 -i <vm-key> -p <vm-port> ubuntu@127.0.0.1 "sync; sudo sync" >/dev/null 2>&1
pid=$(cat /root/vm/qemu.pid 2>/dev/null)
if [ -n "$pid" ]; then kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; fi
echo 0000:01:00.0 > /sys/bus/pci/drivers/vfio-pci/unbind 2>/dev/null
echo 1 > /sys/bus/pci/devices/0000:01:00.0/reset 2>/dev/null
sleep 1
sh /root/vm/vmup.sh >/dev/null 2>&1
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=8 -i <vm-key> -p <vm-port> ubuntu@127.0.0.1 "sudo sh /root/run_guest_case.sh $C $LO $HI $TAG"
