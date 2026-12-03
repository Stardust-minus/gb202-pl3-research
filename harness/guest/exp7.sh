#!/bin/sh
# Experiment 7: 595 FMC + 595 GSP-RM boot ucode, under the 580 driver.
ILOG=/root/insmod_exp7.log
OL=/root/gpuopen_exp7.log
DL=/root/dmesg_exp7.log
rm -f "$ILOG" "$OL" "$DL"
modprobe ecdh_generic
modprobe ecc
rmmod nvidia 2>/dev/null
dmesg -C
insmod /root/src580/kernel-open/nvidia.ko NVreg_RegistryDwords="BF16FmcInject=1 BF16BooterInject=1" > "$ILOG" 2>&1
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
/root/bar0read 0x14dc 0x14e0 >> "$DL" 2>&1
echo EXP7_DONE
