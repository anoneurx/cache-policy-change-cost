#!/bin/sh
# Overnight R17: runs only on mains power, waits without blocking sleep when unplugged, resumes where it stopped.
cd "$(dirname "$0")/.." || exit 1
while :; do
    until [ "$(cat /sys/class/power_supply/AC/online)" = 1 ]; do sleep 20; done
    systemd-inhibit --what=idle:sleep --why="R17 experiment" python3 -m experiments.redis.r17 run; rc=$?
    [ $rc = 0 ] && break
    [ $rc = 3 ] || exit $rc
    sleep 10
done
python3 -m experiments.redis.r17 analyse > results/r17/analysis.log
