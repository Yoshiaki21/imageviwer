#!/bin/sh
# Builds the G5 benchmark folder: 50 images, deterministic (seeded plasma).
# i%5: 0,1 -> JPEG 6000x4000 / 2,3 -> PNG 4000x3000 / 4 -> JPEG XL 4000x3000
set -e
out="$1/写真フォルダ"
mkdir -p "$out"
make_one() {
  i=$1; out=$2; n=$(printf %03d "$i")
  case $((i % 5)) in
    0|1) magick -seed "$i" -size 1200x800 plasma:fractal -resize 6000x4000! -attenuate 0.15 +noise Gaussian -quality 90 "$out/画像_$n.jpg" ;;
    2|3) magick -seed "$i" -size 1000x750 plasma:fractal -resize 4000x3000! -attenuate 0.15 +noise Gaussian "$out/画像_$n.png" ;;
    4)   tmp="$out/.tmp_$n.png"
         magick -seed "$i" -size 1000x750 plasma:fractal -resize 4000x3000! -attenuate 0.15 +noise Gaussian "$tmp"
         cjxl -q 90 --quiet "$tmp" "$out/画像_$n.jxl"; rm "$tmp" ;;
  esac
}
export -f make_one 2>/dev/null || true
for i in $(seq 1 50); do make_one "$i" "$out" & 
  if [ $((i % 16)) -eq 0 ]; then wait; fi
done
wait
