#!/bin/sh
# Guest-side 595 runner with FRTS sysmem dump enabled.
C=$1; LO=$2; HI=$3; TAG=$4
printf 'BF16WprCase=%s;BF16WprValLo=%s;BF16WprValHi=%s;BF16WprOnce=1;BF16DumpFrts=1;BF16FrtsSys=1;BF16FrtsProbe=1;BF16FrtsSkipClear=1\n' "$C" "$LO" "$HI" > /root/reg.txt
sh /root/exp595.sh "$TAG"
echo "===RESULT"
grep -E 'BF16|OPEN|Fatal GSP-FMC|RmInitAdapter|kbif|ltr' \
    /root/dmesg_$TAG.log /root/gpuopen_$TAG.log 2>/dev/null | tail -40
echo "===TAIL"
tail -3 /root/dmesg_$TAG.log 2>/dev/null
