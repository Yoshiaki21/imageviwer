# JPEG XL デコードの計測

計画は `docs/jxl-speedup-plan.md`、結果は `docs/jxl-speedup-results.md`。

- `make_jxl_set.sh <DIR>`: `<DIR>/jxl-set/`（デコード経路ごとに 1 枚）と `<DIR>/写真フォルダ/`（6000×4000 の非可逆 30 枚）を作る。
  seed 固定。ImageMagick 7 と `cjxl` が要る。
- デコード単体（ウォームアップ 2 回＋計測 10 回の中央値・最小値と、各チャンネルの平均値）:
  ```sh
  JXL_BENCH_DIR=<DIR>/jxl-set cargo test --release -- --ignored --nocapture jxl_bench
  ```
- 実際の操作（Linux/KDE 専用。`tools/migration-bench/README.md` を参照）:
  ```sh
  cargo build --release --features perf-log
  BENCH_DIR=<DIR> BENCH_START=画像_001.jxl BENCH_INTERVAL=1.0  tools/migration-bench/drive.py target/release/imageviewer <label> 3
  BENCH_DIR=<DIR> BENCH_START=画像_001.jxl BENCH_INTERVAL=0.03 tools/migration-bench/drive.py target/release/imageviewer <label> 3
  ```
  0.03 秒はキーリピート相当で、先読みが追いつかない状態を作る。
