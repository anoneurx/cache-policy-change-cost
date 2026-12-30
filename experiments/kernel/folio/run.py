"""R18 (exploratory): folio sizes and toggle time for ext4 file data on the laptop's own kernel, in a guest.
python run.py OUTDIR [reps]. Needs /boot/vmlinuz of the running kernel; no root. See docs/PLAN_R17.md."""
import json, os, random, re, shutil, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve(); REPS = int(sys.argv[2]) if len(sys.argv) > 2 else 10
OUT.mkdir(parents=True, exist_ok=True)
W = Path(os.environ["WORK"]); root = W / "root"
shutil.rmtree(root, ignore_errors=True)
for d in ("bin", "proc", "sys", "dev", "data", "mod"): (root / d).mkdir(parents=True)
shutil.copy(shutil.which("busybox"), root / "bin/busybox")
for l in re.findall(r"(/\S+)\s+\(0x", subprocess.run(["ldd", shutil.which("busybox")], capture_output=True, text=True).stdout):
    (root / l[1:]).parent.mkdir(parents=True, exist_ok=True); shutil.copy(l, root / l[1:])
for n, s in (("folios", H / "folios.c"), ("wl", H.parent / "guest/wl.c")):
    subprocess.run(["gcc", "-O2", "-static", "-o", root / "bin" / n, s, "-lm"], check=True)
kv = os.uname().release
mods = []
for m in ("virtio_blk", "ext4"):
    for l in subprocess.run(["/usr/sbin/modprobe", "--show-depends", m], capture_output=True, text=True, check=True).stdout.splitlines():
        p = Path(l.split()[1]); n = p.name.removesuffix(".xz")
        if n not in mods:
            mods.append(n); (root / "mod" / n).write_bytes(subprocess.run(["xz", "-dc", p], capture_output=True, check=True).stdout)
random.seed(18)
cells = [(g, ra) for g in (256, 512, 1024, 2048, 4096) for ra in (128, 0)] + [(0, 128)]
random.shuffle(cells)
job = [f"cell {g} {ra}" for g, ra in cells]
init = f"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t proc p /proc; mount -t sysfs s /sys; mount -t devtmpfs d /dev
for m in {' '.join(mods)}; do insmod /mod/$m || echo "INSMOD_FAIL $m"; done
mke2fs -V 2>/dev/null
mount -t ext4 /dev/vda /data || echo MOUNT_FAIL
if [ ! -f /data/data.bin ]; then dd if=/dev/zero of=/data/data.bin bs=1M count=4096 2>/dev/null; sync; fi
echo "KERNEL $(uname -r) thp=$(cat /sys/kernel/mm/transparent_hugepage/enabled)"
cell() {{  # one fill, then REPS toggles each way; a folio count before the first and after the last
  echo 3 > /proc/sys/vm/drop_caches; echo y > /sys/kernel/mm/lru_gen/enabled
  echo $2 > /sys/block/vda/queue/read_ahead_kb
  q=$(($1*262144)); if [ $1 != 0 ]; then for i in 0 1 2 3; do wl seq /data/data.bin $((i*q)) $q 1 >/dev/null & done; wait; fi
  echo "CELL mib=$1 ra=$2 cached=$(awk '$1=="Cached:"{{print $2}}' /proc/meminfo)"
  folios; k=0; while [ $k -lt {REPS} ]; do wl toggle n; wl toggle y; k=$((k+1)); done; folios
}}
{chr(10).join(job)}
echo ALLDONE
umount /data; poweroff -f
"""
(root / "init").write_text(init); os.chmod(root / "init", 0o755)
subprocess.run(f"cd {root} && find . | cpio -o -H newc --quiet | gzip -1 > {W}/i.gz", shell=True, check=True)
img = W / "d.img"
if not img.exists():
    subprocess.run(["truncate", "-s", "5G", img], check=True)
    subprocess.run(["/usr/sbin/mkfs.ext4", "-q", "-F", img], check=True)
p = subprocess.run(["timeout", "2400", "qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", "6144", "-smp", "4", "-nographic", "-no-reboot",
    "-nodefaults", "-serial", "stdio", "-kernel", f"/boot/vmlinuz-{kv}", "-initrd", f"{W}/i.gz", "-append", "console=ttyS0 panic=-1 loglevel=3",
    "-drive", f"file={img},format=raw,if=virtio,cache=writeback,discard=unmap,detect-zeroes=unmap"], capture_output=True, text=True)
(OUT / "console.log").write_text(p.stdout + p.stderr)
rows = []
for l in p.stdout.splitlines():
    kvs = dict(x.split("=", 1) for x in l.split()[1:] if "=" in x)
    if l.startswith("CELL"): rows.append({**{k: int(v) for k, v in kvs.items()}, "lru": [], "to_classic_ms": [], "to_mglru_ms": []})
    elif "mode=folios" in l: rows[-1]["lru"].append({k: int(v) for k, v in kvs.items() if k != "mode"})
    elif "mode=toggle" in l: rows[-1]["to_classic_ms" if kvs["value"] == "n" else "to_mglru_ms"].append(1e3 * float(kvs["elapsed_s"]))
rows.sort(key=lambda r: (-r["ra"], r["mib"]))
(OUT / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
m = lambda x: f"{sum(x) / len(x):6.1f} ({min(x):.1f}-{max(x):.1f})"
for r in rows: print(r["mib"], "ra", r["ra"], r["cached"] // 1024, "MiB", r["lru"][0], "after", r["lru"][-1]["folios"], "| n", m(r["to_classic_ms"]), "| y", m(r["to_mglru_ms"]))
print(len(rows), "cells of", len(job), "done:", "ALLDONE" in p.stdout, kv)
