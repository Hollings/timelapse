# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

A Windows + WSL timelapse creator for Canon EOS R5 RAW (CR3) and JPEG image sequences. Single-file tkinter GUI (`timelapse_gui.py`) that shells out to WSL for all image/video processing.

## Running

```bash
# GUI (Windows)
python timelapse_gui.py
# or double-click "Timelapse Creator.bat"

# CLI (WSL)
./make_timelapse.sh -d 60        # 60 second timelapse
./make_timelapse.sh -f 24        # 24 fps
```

## Architecture

Everything lives in `timelapse_gui.py` (~1400 lines). Three classes:

- **RangeSlider** - Custom double-thumb canvas slider for frame range selection
- **CropWindow** - Modal window for visual crop region selection with aspect ratio/resolution presets. Handles coordinate transforms between rotated display and unrotated ffmpeg crop coordinates.
- **TimelapseGUI** - Main app. Manages folder scanning, dimension detection, and timelapse encoding.

### Processing Pipeline

The app runs on Windows but all heavy lifting happens via `subprocess.run(["wsl", "bash", "-c", ...])`:

1. **CR3 flow**: exiftool extracts embedded JPEGs from RAW files into `converted/`, then ffmpeg encodes them
2. **JPEG flow**: copies selected frames (with skip factor) into `temp_seq/` as numbered sequence, then ffmpeg encodes

ffmpeg filter chain order: crop -> rotation -> scaling -> deflicker

### Path Handling

All Windows paths must be converted to WSL mount paths before passing to WSL commands. Use `_to_wsl_path()` which handles any drive letter (`C:` -> `/mnt/c`, `D:` -> `/mnt/d`, etc.). Never hardcode a specific drive letter in path conversions.

## External Dependencies (installed in WSL)

- `exiftool` - CR3 metadata and embedded JPEG extraction
- `ffprobe` - image dimension detection
- `ffmpeg` - video encoding (libx264)

## Python Dependencies

- `tkinter`, `Pillow` (PIL) - GUI and image preview
- Everything else is stdlib

## Key Conventions

- Output files are timestamped: `timelapse_YYYY-MM-DD_HH-MM-SS.mp4`
- Crop coordinates are stored in unrotated image space (ffmpeg applies crop before rotation)
- Frame range is 1-indexed in the UI but converted to 0-indexed for file list slicing
- Dry runs produce 30 frames with `_dryrun` suffix
- Avoid emoji/unicode symbols in Python output strings (Windows console encoding issues)
