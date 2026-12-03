#!/bin/bash
# usage: fwrun.sh [spec...]
FW=/lib/firmware/nvidia/580.178.04/gsp_ga10x.bin
/root/nv/stop_gpu.sh
cp -f $FW.orig $FW
if [ $# -gt 0 ]; then python3 -I /root/nv/fw_patch.py "$@" || exit 1; fi
dmesg -C >/dev/null
modprobe --ignore-install nvidia NVreg_EnableGpuFirmwareLogs=1 || { echo LOADFAIL; exit 1; }
for i in $(seq 1 30); do dmesg | grep -q "NVRM: loading" && break; sleep 0.5; done
nvidia-smi -L >/dev/null 2>&1
sleep 6
mkdir -p /root/nv/fwlog
LOG=/root/nv/fwlog/$(date +%Y%m%d_%H%M%S).txt
dmesg > "$LOG"
echo "LOG $LOG"
grep -iE "NVRM|SIG|0x1d|0x4a|0xb|FSP" "$LOG" | tail -40
rmmod nvidia
cp -f $FW.orig $FW
