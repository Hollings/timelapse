#!/bin/bash
set -e

# Timelapse creator for Canon CR3 files
# Put your RAW files in ./raw, output goes to ./converted and timelapse.mp4
#
# Usage:
#   ./make_timelapse.sh              # 60 second timelapse (default)
#   ./make_timelapse.sh -d 30        # 30 second timelapse
#   ./make_timelapse.sh -f 24        # 24 fps timelapse
#   ./make_timelapse.sh -d 60 -w 3840   # 60s at 4K
#   ./make_timelapse.sh --no-deflicker  # disable deflicker

# Defaults
DURATION=""
FPS=""
WIDTH="1920"
DEFLICKER=true
RAW_DIR="raw"

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -d|--duration) DURATION="$2"; shift 2 ;;
        -f|--fps) FPS="$2"; shift 2 ;;
        -w|--width) WIDTH="$2"; shift 2 ;;
        -r|--raw) RAW_DIR="$2"; shift 2 ;;
        --no-deflicker) DEFLICKER=false; shift ;;
        -h|--help)
            echo "Usage: $0 [options]"
            echo "  -d, --duration SEC   Set output duration in seconds"
            echo "  -f, --fps FPS        Set frame rate (overrides duration)"
            echo "  -w, --width PIXELS   Output width (default: 1920)"
            echo "  -r, --raw DIR        RAW folder (default: ./raw)"
            echo "  --no-deflicker       Disable deflicker filter"
            exit 0
            ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

# Default to 60s duration if neither specified
if [ -z "$DURATION" ] && [ -z "$FPS" ]; then
    DURATION=60
fi

# Check for raw folder
if [ ! -d "$RAW_DIR" ]; then
    echo "Error: $RAW_DIR folder not found. Put your CR3 files there."
    exit 1
fi

# Count CR3 files
count=$(ls -1 "$RAW_DIR"/*.CR3 2>/dev/null | wc -l)
if [ "$count" -eq 0 ]; then
    echo "Error: No CR3 files found in $RAW_DIR"
    exit 1
fi

echo "Found $count CR3 files"

# Create converted folder
mkdir -p converted

# Extract embedded JPEGs
echo "Extracting embedded JPEGs..."
exiftool -b -JpgFromRaw -w converted/%f.jpg -ext cr3 "$RAW_DIR/" 2>/dev/null

converted_count=$(ls -1 converted/*.jpg 2>/dev/null | wc -l)
echo "Extracted $converted_count JPEGs"

# Calculate framerate
if [ -n "$FPS" ]; then
    fps="$FPS"
    duration=$(echo "scale=1; $converted_count / $fps" | bc)
    echo "Using ${fps} fps -> ${duration}s timelapse"
else
    fps=$(echo "scale=2; $converted_count / $DURATION" | bc)
    echo "Creating ${DURATION}s timelapse at ${fps} fps"
fi

# Build filter
VF="scale=${WIDTH}:-2"
if [ "$DEFLICKER" = true ]; then
    VF="${VF},deflicker=mode=pm:size=10"
fi

# Create timelapse
ffmpeg -y -framerate "$fps" -pattern_type glob -i 'converted/*.jpg' \
    -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p \
    -vf "$VF" \
    timelapse.mp4 2>&1 | grep -E "^frame|^video" || true

echo ""
echo "Done! Output: timelapse.mp4"
ls -lh timelapse.mp4
