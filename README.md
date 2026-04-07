# Timelapse Creator

A Windows GUI for creating timelapses from Canon EOS R5 RAW (CR3) or JPEG image sequences. All heavy processing runs in WSL2.

![Screenshot](screenshot.png)

![Python](https://img.shields.io/badge/python-3.8+-blue) ![Platform](https://img.shields.io/badge/platform-Windows%20%2B%20WSL2-lightgrey)

## Features

- Supports CR3 RAW files (extracts embedded JPEGs via exiftool) and plain JPEGs
- Visual crop tool with aspect ratio presets and resolution snapping
- Frame range selection with a double-thumb slider
- Rotation (90 CW/CCW, 180)
- Deflicker filter (temporal averaging)
- Hardware encoder detection: NVENC, AMF, QSV — falls back to libx264
- Speed presets: fast / balanced / quality
- Dry run mode (30-frame preview)
- Parallel segment encoding — ~5x faster than single-pass on multi-core CPUs

## Platform Support

The app auto-detects the runtime environment at startup:

| Platform | How it works |
|----------|-------------|
| **Windows + WSL2** | Commands run via `wsl bash -c ...` (recommended, best performance) |
| **Windows native** | Uses Git Bash if available, otherwise falls back to cmd.exe |
| **macOS** | Native `bash`, ffmpeg/exiftool via Homebrew |
| **Linux** | Native `bash`, ffmpeg/exiftool via apt/dnf/pacman |

## Requirements

**Python:**
- Python 3.8+
- `Pillow` (`pip install Pillow`)

**ffmpeg + exiftool:**

| Platform | Install |
|----------|---------|
| Windows (WSL2) | `sudo apt install ffmpeg exiftool` |
| Windows native | [ffmpeg.org](https://ffmpeg.org/download.html) + [exiftool.org](https://exiftool.org) — add both to PATH |
| macOS | `brew install ffmpeg exiftool` |
| Linux | `sudo apt install ffmpeg libimage-exiftool-perl` |

`exiftool` is only needed for CR3 RAW files.

## Usage

**Windows:** Double-click `Timelapse Creator.bat`, or:

```
python timelapse_gui.py
```

**macOS / Linux:**
```
python3 timelapse_gui.py
```

1. Point it at a folder of JPEGs or CR3 files
2. Set FPS, resolution, and any crop/rotation
3. Hit **Create Timelapse**

Output is saved to the same folder as the source images, named `timelapse_YYYY-MM-DD_HH-MM-SS.mp4`.

## How It Works

The GUI runs on Windows but shells out to WSL for all processing:

1. **CR3 flow**: `exiftool` extracts embedded JPEGs into `converted/`, then encodes
2. **JPEG flow**: selected frames are encoded directly from their Windows paths via `/mnt/` mount

### Parallel encoding

For large sequences (1000+ frames), the frame list is split into N segments (up to 12), each encoded simultaneously with `libx264 ultrafast` using 2 threads. The segments are then joined with `-c:v copy` (no re-encode). An optional deflicker pass runs on the final joined video.

On a Ryzen 9 5900X with 5284 × 45MP JPEGs, this cuts encode time from ~10 minutes to ~2 minutes.

## Files

| File | Purpose |
|------|---------|
| `timelapse_gui.py` | Main GUI application (~1600 lines) |
| `make_timelapse.sh` | CLI wrapper for headless use |
| `benchmark.py` | Performance benchmark script |
| `tl_prescale.py` | PIL draft-mode parallel prescaler (experimental) |
| `tl_resize.sh` | ffmpeg resize helper used by benchmark |
