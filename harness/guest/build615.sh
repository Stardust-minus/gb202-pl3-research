#!/bin/sh
cd /root/src615 || exit 1
touch src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c
make modules -j8 > /root/build615c.log 2>&1
rc=$?
echo BUILD_RC=$rc
tail -30 /root/build615c.log
exit $rc
