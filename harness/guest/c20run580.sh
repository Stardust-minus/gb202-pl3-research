#!/bin/sh
# Guest-side C20 scan runner. usage: c20run580.sh <off> <us> <sweep> <mask> <rev> <tag>
OFF=$1; US=$2; SW=$3; MK=$4; REV=$5; TAG=$6
pkill -f /root/gpuopen 2>/dev/null
sleep 1
rmmod nvidia 2>/dev/null
modprobe ecdh_generic 2>/dev/null
modprobe ecc 2>/dev/null
printf 'BF16WprCase=0;BF16FmcRaceOn=1;BF16FmcRaceOff=%s;BF16FmcRaceUs=%s;BF16FmcRaceSweep=%s;BF16FmcRaceMask=%s;BF16FmcRaceRevertUs=%s\n' "$OFF" "$US" "$SW" "$MK" "$REV" > /root/reg580race.txt
dmesg -C
insmod /root/src580/kernel-open/nvidia.ko NVreg_RegistryDwords="$(cat /root/reg580race.txt)"
RC=$?
MAJ=$(awk '/nvidia$|nvidiactl$/{print $1; exit}' /proc/devices)
mknod -m 666 /dev/nvidia0 c "$MAJ" 0 2>/dev/null
mknod -m 666 /dev/nvidiactl c "$MAJ" 255 2>/dev/null
nohup /root/gpuopen > /root/gpuopen_c20_$TAG.log 2>&1 &
sleep 6
dmesg > /root/dmesg_c20_$TAG.log
echo "== INSMOD_RC=$RC"
echo "== OPEN"; cat /root/gpuopen_c20_$TAG.log
echo "== REG"; cat /root/reg580race.txt
echo "== KEY"
grep -E "BF16: RACE|BF16: HDR|BF16: DUMP|SEND_DONE|GSP-FMC reported|P63 ready|RmInitAdapter failed|Max GSP" /root/dmesg_c20_$TAG.log | tail -30
