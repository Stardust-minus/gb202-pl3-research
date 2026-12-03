#!/bin/sh
# Matrix run: insmod with the registry dwords from /root/reg.txt.
TAG=${1:-m}
ILOG=/root/insmod_${TAG}.log
OL=/root/gpuopen_${TAG}.log
DL=/root/dmesg_${TAG}.log
RD=$(cat /root/reg.txt)
echo "RD=$RD" > "$ILOG"
rm -f "$OL" "$DL"
modprobe ecdh_generic
modprobe ecc
rmmod nvidia 2>/dev/null
dmesg -C
insmod /root/src580/kernel-open/nvidia.ko NVreg_RegistryDwords="$RD" >> "$ILOG" 2>&1
echo "INSMOD_RC=$?" >> "$ILOG"
MAJ=$(awk '/nvidia$|nvidiactl$/{print $1; exit}' /proc/devices)
mknod -m 666 /dev/nvidia0 c "$MAJ" 0 2>/dev/null
mknod -m 666 /dev/nvidiactl c "$MAJ" 255 2>/dev/null
nohup /root/gpuopen > "$OL" 2>&1 &
n=0
while [ $n -lt 150 ]; do
  grep -q OPEN "$OL" 2>/dev/null && break
  sleep 1
  n=$((n+1))
done
cat "$OL"
sleep 3
dmesg > "$DL"
/root/bar0read 0x14dc >> "$DL" 2>&1
echo "DONE_$TAG"
