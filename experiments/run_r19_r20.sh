#!/bin/sh
# R19b beside R20 (light load); then R19a, R19c and both analyses. Resumes when started again.
cd "$(dirname "$0")/.." || exit 1
P="python3 -m experiments.redis"
$P.r19 b > results/r19/b.log 2>&1 &
B=$!
while pgrep -f "experiments.redis.r6 r20" > /dev/null; do sleep 10; done
wait $B
$P.r19 a > results/r19/a.log 2>&1
$P.r19 c > results/r19/c.log 2>&1
$P.r20 "$(ls -d results/r20/r20/*/ | tail -n 1)" > results/r20/analysis.log 2>&1
$P.r19 analyse > results/r19/analysis.log 2>&1
echo done > results/r19/DONE
