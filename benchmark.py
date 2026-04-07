"""
Final benchmark comparing old single-pass vs new parallel-segment approach.
Run: python -u benchmark.py
"""
import subprocess
import os
import time
import glob

WORK_DIR = os.path.dirname(os.path.abspath(__file__))
CONVERTED = os.path.join(WORK_DIR, "converted")
# Convert Windows path to WSL mount path dynamically
def _win_to_wsl(p):
    p = p.replace("\\", "/")
    if len(p) >= 2 and p[1] == ':':
        p = f"/mnt/{p[0].lower()}{p[2:]}"
    return p
WSL_WORK = _win_to_wsl(WORK_DIR)
FPS = 30.0


def wsl(cmd, timeout=300):
    start = time.time()
    r = subprocess.run(["wsl", "bash", "-c", cmd], capture_output=True, text=True, timeout=timeout)
    return r, time.time() - start


def get_files():
    return sorted(set(
        glob.glob(os.path.join(CONVERTED, "*.JPG")) +
        glob.glob(os.path.join(CONVERTED, "*.jpg"))
    ))


def to_wsl(win_path):
    p = win_path.replace("\\", "/")
    if len(p) >= 2 and p[1] == ':':
        p = f"/mnt/{p[0].lower()}{p[2:]}"
    return p


def build_concat(files, fps, out_path):
    dur = 1.0 / fps
    with open(out_path, 'w', newline='\n') as f:
        for p in files:
            wp = to_wsl(p).replace("'", "'\\''")
            f.write(f"file '{wp}'\n")
            f.write(f"duration {dur:.6f}\n")


def get_size_mb(wsl_path):
    r, _ = wsl(f'stat -c%s "{wsl_path}" 2>/dev/null || echo 0')
    return int(r.stdout.strip() or 0) / 1024 / 1024


def main():
    files = get_files()
    n = len(files)
    print(f"Final benchmark: {n} frames, {FPS}fps, 2K output")
    print(f"CPU: Ryzen 9 5900X (24 logical), GPU: NVENC")
    print()

    out = f"{WSL_WORK}/bench_out.mp4"
    scale_vf = "scale='if(gt(iw,ih),2560,-2)':'if(gt(iw,ih),-2,2560)'"

    # ------------------------------------------------------------------ #
    # OLD: single-pass libx264 veryfast (what users had before changes)   #
    # ------------------------------------------------------------------ #
    concat_win = os.path.join(WORK_DIR, "bench_concat.txt")
    build_concat(files, FPS, concat_win)
    wsl_concat = f"{WSL_WORK}/bench_concat.txt"

    print("OLD (single-pass libx264 veryfast + scale + deflicker):")
    r, t1 = wsl(
        f'ffmpeg -threads 0 -f concat -safe 0 -i "{wsl_concat}" -r {FPS} '
        f'-c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p '
        f'-vf "{scale_vf},deflicker=mode=am:size=3" -y "{out}" 2>&1 | tail -1',
        timeout=600
    )
    size = get_size_mb(out)
    print(f"  {t1:.1f}s  {size:.0f}MB  {'OK' if size > 0.1 else 'FAILED'}")
    wsl(f'rm -f "{out}"')
    os.remove(concat_win)

    # ------------------------------------------------------------------ #
    # NEW: parallel segment encode (12 segs x 2 threads) + copy join     #
    # ------------------------------------------------------------------ #
    print("\nNEW (12 parallel segments + copy join, no deflicker):")
    t_new_start = time.time()

    # Build 12 segment concat files
    dur = 1.0 / FPS
    chunk = n // 12
    for i in range(12):
        s = i * chunk; e = (i + 1) * chunk if i < 11 else n
        seg_win = os.path.join(WORK_DIR, f"bench_seg{i}.txt")
        with open(seg_win, 'w', newline='\n') as f:
            for p in files[s:e]:
                wp = to_wsl(p).replace("'", "'\\''")
                f.write(f"file '{wp}'\n")
                f.write(f"duration {dur:.6f}\n")

    # Spawn 12 ffmpeg instances
    procs = []
    for i in range(12):
        wsl_seg = f"{WSL_WORK}/bench_seg{i}.txt"
        cmd = (
            f'ffmpeg -threads 2 -f concat -safe 0 -i "{wsl_seg}" -r {FPS} '
            f'-c:v libx264 -preset ultrafast -crf 18 -pix_fmt yuv420p '
            f'-force_key_frames 00:00:00 -vf "{scale_vf}" '
            f'-y /tmp/bench_seg{i}.mp4 2>/dev/null'
        )
        procs.append(subprocess.Popen(["wsl", "bash", "-c", cmd],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    for p in procs: p.wait()
    t_enc = time.time() - t_new_start

    # Join
    join_win = os.path.join(WORK_DIR, "bench_join.txt")
    with open(join_win, 'w', newline='\n') as f:
        for i in range(12): f.write(f"file '/tmp/bench_seg{i}.mp4'\n")
    wsl_join = f"{WSL_WORK}/bench_join.txt"
    wsl(f'ffmpeg -f concat -safe 0 -i "{wsl_join}" -c:v copy -y "{out}" 2>/dev/null')
    t_total = time.time() - t_new_start
    size = get_size_mb(out)
    print(f"  encode: {t_enc:.1f}s  join: {t_total-t_enc:.1f}s  total: {t_total:.1f}s  {size:.0f}MB  {'OK' if size > 0.1 else 'FAILED'}")
    wsl(f'rm -f "{out}" /tmp/bench_seg*.mp4')
    for i in range(12):
        try: os.remove(os.path.join(WORK_DIR, f"bench_seg{i}.txt"))
        except: pass
    os.remove(join_win)

    # ------------------------------------------------------------------ #
    # NEW with deflicker post-pass                                         #
    # ------------------------------------------------------------------ #
    print("\nNEW (parallel segments + deflicker post-pass):")
    t_start = time.time()

    for i in range(12):
        s = i * chunk; e = (i + 1) * chunk if i < 11 else n
        seg_win = os.path.join(WORK_DIR, f"bench_seg{i}.txt")
        with open(seg_win, 'w', newline='\n') as f:
            for p in files[s:e]:
                wp = to_wsl(p).replace("'", "'\\''")
                f.write(f"file '{wp}'\n")
                f.write(f"duration {dur:.6f}\n")

    procs = []
    for i in range(12):
        wsl_seg = f"{WSL_WORK}/bench_seg{i}.txt"
        cmd = (
            f'ffmpeg -threads 2 -f concat -safe 0 -i "{wsl_seg}" -r {FPS} '
            f'-c:v libx264 -preset ultrafast -crf 18 -pix_fmt yuv420p '
            f'-force_key_frames 00:00:00 -vf "{scale_vf}" '
            f'-y /tmp/bench_seg{i}.mp4 2>/dev/null'
        )
        procs.append(subprocess.Popen(["wsl", "bash", "-c", cmd],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    for p in procs: p.wait()

    join_win = os.path.join(WORK_DIR, "bench_join.txt")
    with open(join_win, 'w', newline='\n') as f:
        for i in range(12): f.write(f"file '/tmp/bench_seg{i}.mp4'\n")
    wsl_join = f"{WSL_WORK}/bench_join.txt"
    wsl(f'ffmpeg -f concat -safe 0 -i "{wsl_join}" -c:v copy -y /tmp/bench_joined.mp4 2>/dev/null')

    wsl(
        f'ffmpeg -threads 0 -i /tmp/bench_joined.mp4 '
        f'-c:v libx264 -preset ultrafast -crf 18 -pix_fmt yuv420p '
        f'-vf "deflicker=mode=am:size=3" -y "{out}" 2>/dev/null'
    )
    t_total = time.time() - t_start
    size = get_size_mb(out)
    print(f"  total: {t_total:.1f}s  {size:.0f}MB  {'OK' if size > 0.1 else 'FAILED'}")
    wsl(f'rm -f "{out}" /tmp/bench_seg*.mp4 /tmp/bench_joined.mp4')
    for i in range(12):
        try: os.remove(os.path.join(WORK_DIR, f"bench_seg{i}.txt"))
        except: pass
    try: os.remove(join_win)
    except: pass

    # Extrapolate
    print(f"\n{'='*55}")
    print(f"EXTRAPOLATION TO 5284 FRAMES:")
    print(f"  Old (single-pass):          {t1*(5284/n)/60:.1f} min")
    print(f"  New (parallel, no deflicker): {t_total*(5284/n)/60:.1f} min (worst case - using deflicker time)")
    print(f"  Speedup: ~{t1/t_total:.1f}x")
    print(f"{'='*55}")


if __name__ == "__main__":
    main()
