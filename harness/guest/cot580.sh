#!/bin/sh
TAG=${1:-cot8}
pkill -f /root/gpuopen 2>/dev/null
sleep 1
rmmod nvidia 2>/dev/null
modprobe ecdh_generic 2>/dev/null
modprobe ecc 2>/dev/null
dmesg -C
insmod /root/src580/kernel-open/nvidia.ko NVreg_RegistryDwords="BF16FrtsSys=1"
MAJ=$(awk '/nvidia$|nvidiactl$/{print $1; exit}' /proc/devices)
mknod -m 666 /dev/nvidia0 c "$MAJ" 0 2>/dev/null
mknod -m 666 /dev/nvidiactl c "$MAJ" 255 2>/dev/null
nohup /root/gpuopen > /root/gpuopen_${TAG}.log 2>&1 &
sleep 12
dmesg > /root/dmesg_${TAG}.log
echo "== OPEN"
cat /root/gpuopen_${TAG}.log 2>/dev/null
echo "== KEY"
grep -E 'COT|Fatal|SEND_DONE|P63|frts|BF16|RmInit' /root/dmesg_${TAG}.log 2>/dev/null | tail -25
