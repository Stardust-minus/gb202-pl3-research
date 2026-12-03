#!/bin/sh
# 580 WprMeta matrix runner. usage: wprrun580.sh <case> <lohex> <hihex> <tag> [once]
C=$1; LO=$2; HI=$3; TAG=$4; ONCE=${5:-0}
pkill -f /root/gpuopen 2>/dev/null
sleep 1
rmmod nvidia 2>/dev/null
modprobe ecdh_generic 2>/dev/null
modprobe ecc 2>/dev/null
printf 'BF16WprCase=%s;BF16WprValLo=%s;BF16WprValHi=%s;BF16WprOnce=%s\n' "$C" "$LO" "$HI" "$ONCE" > /root/reg580.txt
dmesg -C
insmod /root/src580/kernel-open/nvidia.ko NVreg_RegistryDwords="$(cat /root/reg580.txt)"
RC=$?
MAJ=$(awk '/nvidia$|nvidiactl$/{print $1; exit}' /proc/devices)
mknod -m 666 /dev/nvidia0 c "$MAJ" 0 2>/dev/null
mknod -m 666 /dev/nvidiactl c "$MAJ" 255 2>/dev/null
nohup /root/gpuopen > /root/gpuopen_wpr580_$TAG.log 2>&1 &
sleep 8
dmesg > /root/dmesg_wpr580_$TAG.log
echo "== INSMOD_RC=$RC"
echo "== OPEN"; cat /root/gpuopen_wpr580_$TAG.log
echo "== LSMOD"; lsmod | grep nvidia
echo "== REG"; cat /root/reg580.txt
echo "== KEY"
grep -E "GSP-FMC reported|P63 ready|Max GSP-RM|RmInitAdapter failed|WPR RT|WPR2" /root/dmesg_wpr580_$TAG.log | tail -12
