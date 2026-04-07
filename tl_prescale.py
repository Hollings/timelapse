"""
Parallel pre-scale using PIL draft mode (DCT 1/4 decode) + multiprocessing.
Usage: python3 tl_prescale.py <file_list.txt> <out_dir> <target_width> <num_workers>
"""
import sys
import os
import multiprocessing
from PIL import Image


def resize_one(args):
    src, out_dir, target_width = args
    try:
        base = os.path.basename(src)
        out = os.path.join(out_dir, base)
        img = Image.open(src)
        # Draft mode: hint the JPEG decoder to decode at 1/4 native size via DCT
        # For 8192px source -> target 2560px, we decode at ~2048px and scale up slightly
        target_h = round(img.height * target_width / img.width)
        img.draft("RGB", (target_width, target_h))
        img.load()
        # Resize to exact target (draft gives nearest 1/N, may need slight adjustment)
        actual_w, actual_h = img.size
        final_h = round(actual_h * target_width / actual_w)
        img = img.resize((target_width, final_h), Image.BILINEAR)
        img.save(out, quality=85, optimize=False, subsampling=0)
        return True
    except Exception as e:
        print(f"ERROR {src}: {e}", file=sys.stderr)
        return False


def main():
    if len(sys.argv) < 5:
        print("Usage: tl_prescale.py <file_list.txt> <out_dir> <target_width> <num_workers>")
        sys.exit(1)

    list_path, out_dir, target_width, num_workers = (
        sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    )

    with open(list_path) as f:
        files = [line.strip() for line in f if line.strip()]

    os.makedirs(out_dir, exist_ok=True)

    tasks = [(f, out_dir, target_width) for f in files]

    with multiprocessing.Pool(num_workers) as pool:
        results = pool.map(resize_one, tasks)

    ok = sum(results)
    fail = len(results) - ok
    if fail:
        print(f"WARNING: {fail} files failed", file=sys.stderr)
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
