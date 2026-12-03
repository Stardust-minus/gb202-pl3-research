#!/bin/bash
L=$1; n=0
while IFS= read -r line; do
  [ -z "$line" ] && continue
  sec=${line%% *}; spec=${line#* }; n=$((n+1))
  if [ "$sec" != "none" ]; then python3 /root/nv/mksec.py "$sec" >/dev/null || { echo FAILM; exit 1; }; fi
  bash /root/nv/setvar.sh $spec >/dev/null 2>&1 || { echo FAIL $line; exit 1; }
  cp /root/nv/src580/kernel-open/nvidia.ko /root/nv/variants/${L}_$n.ko || exit 1
  echo "BUILT $n $line"
done
python3 /root/nv/mksec.py normal >/dev/null 2>&1
