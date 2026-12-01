#!/bin/sh
# Builds the JPEG XL benchmark sets under <DIR>, deterministic (seeded plasma).
# Needs ImageMagick 7 (`magick`) and libjxl's `cjxl`.
#
#   <DIR>/jxl-set/      one file per decoding path, for the decode-only bench
#                       (`jxl_bench` in src/media/bench.rs)
#   <DIR>/写真フォルダ/  30 lossy 6000x4000 JPEG XL images 画像_001.jxl … for
#                       tools/migration-bench/drive.py (BENCH_START=画像_001.jxl)
set -e
[ -n "$1" ] || { echo "usage: $0 <DIR>" >&2; exit 2; }
set_dir="$1/jxl-set"
view_dir="$1/写真フォルダ"
tmp="$1/.tmp-jxl-bench"
mkdir -p "$set_dir" "$view_dir" "$tmp"

# A photo-like source: smooth plasma, upscaled, with fine noise so the encoder
# cannot cheat on flat areas. $1 seed, $2 WxH, $3 output, rest extra options.
source_png() {
  seed=$1; size=$2; out=$3; shift 3
  w=${size%x*}; h=${size#*x}
  magick -seed "$seed" -size "$((w / 5))x$((h / 5))" plasma:fractal -resize "${size}!" \
    -attenuate 0.15 +noise Gaussian "$@" "$out"
}

source_png 1 6000x4000 "$tmp/rgb24.png" -depth 8 &
source_png 2 3840x2160 "$tmp/rgb8.png" -depth 8 &
source_png 3 3840x2160 "$tmp/rgba8.png" -depth 8 \
  \( +clone -colorspace gray -level 20%,80% \) -alpha off -compose copy_opacity -composite &
source_png 4 3840x2160 "$tmp/rgb16.png" -depth 16 &
source_png 5 3840x2160 "$tmp/gray8.png" -colorspace gray -depth 8 &
source_png 6 2048x1536 "$tmp/float.pfm" -depth 32 -define quantum:format=floating-point &
wait

cjxl --quiet -d 1               "$tmp/rgb24.png"  "$set_dir/lossy_24mp.jxl" &
cjxl --quiet -d 1               "$tmp/rgb8.png"   "$set_dir/lossy_8mp.jxl" &
cjxl --quiet -d 0               "$tmp/rgb8.png"   "$set_dir/lossless_8mp.jxl" &
cjxl --quiet -d 0 -e 1          "$tmp/rgb8.png"   "$set_dir/lossless_fast.jxl" &
cjxl --quiet -d 1               "$tmp/rgba8.png"  "$set_dir/alpha_8mp.jxl" &
cjxl --quiet -d 1               "$tmp/rgb16.png"  "$set_dir/hdr16_8mp.jxl" &
cjxl --quiet -d 1               "$tmp/gray8.png"  "$set_dir/gray_8mp.jxl" &
cjxl --quiet -d 1 -p            "$tmp/rgb8.png"   "$set_dir/progressive.jxl" &
cjxl --quiet -d 1               "$tmp/float.pfm"  "$set_dir/float_3mp.jxl" &
wait

# The viewer set: 30 different photos, 16 encodes at a time.
for i in $(seq 1 30); do
  n=$(printf %03d "$i")
  (source_png "$((100 + i))" 6000x4000 "$tmp/v$n.png" -depth 8 &&
    cjxl --quiet -d 1 "$tmp/v$n.png" "$view_dir/画像_$n.jxl" && rm "$tmp/v$n.png") &
  if [ $((i % 16)) -eq 0 ]; then wait; fi
done
wait
rm -rf "$tmp"
ls -l "$set_dir" "$view_dir" | head -50
