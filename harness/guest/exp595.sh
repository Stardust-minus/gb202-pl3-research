#!/bin/sh
# Native 595.99.02 stack boot / matrix run.
TAG=${1:-n595}
ILOG=/root/insmod_${TAG}.log
OL=/root/gpuopen_${TAG}.log
DL=/root/dmesg_${TAG}.log
RD=$(cat /root/reg.txt 2>/dev/null)
echo "RD=$RD" > "$ILOG"
rm -f "$OL" "$DL"
modprobe ecdh_generic
modprobe ecc
pkill -f /root/gpuopen 2>/dev/null
sleep 1
rmmod nvidia 2>/dev/null
dmesg -C
if [ -n "$RD" ]; then
  insmod /root/src595/kernel-open/nvidia.ko NVreg_RegistryDwords="$RD" >> "$ILOG" 2>&1
else
  insmod /root/src595/kernel-open/nvidia.ko >> "$ILOG" 2>&1
fi
echo "INSMOD_RC=$?" >> "$ILOG"
MAJ=$(awk '/nvidia$|nvidiactl$/{print $1; exit}' /proc/devices)
echo "MAJ=$MAJ" >> "$ILOG"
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
