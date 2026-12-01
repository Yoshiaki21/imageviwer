# gpui-kit 移行の検証用スクリプト（Linux / KDE Wayland 専用）

`MIGRATION_gpui-kit_0.6_to_0.11.md` の G4（動作確認）・G5（性能計測）を `/dev/uinput` で自動化する。
入力は画面全体に送られる。各スクリプトは最初の操作がビュワーに届いたことをログで確かめ、届かなければ中断する。

- `make_set.sh <BENCH_DIR>`: 計測フォルダ `写真フォルダ`（50 枚、seed 固定。ImageMagick と cjxl が要る）
- `drive.py <exe> <label> [runs]`: G5。起動・→ 10 回・ズーム／パンを runs 回行い中央値を出す。
  `BENCH_START`（開く画像。既定 `画像_001.jpg`）と `BENCH_INTERVAL`（→ の間隔の秒数。既定 1.0）で変えられる
- `g4.py <exe> <label>`: G4 の自動確認（`G4_X11=1` で X11 バックエンド）。スクショは `g4-<label>/shots`
- `wheelprobe.py <exe> wayland|x11`: Ctrl なしホイール 1 ノッチごとの切替数
- `moddrag.py <exe> <label> wayland|x11`: 拡大中に Ctrl・Shift を押したままドラッグして離したあと、クリックがクリックとして扱われるか

exe は `cargo build --release --features perf-log` のもの。どれも `BENCH_DIR=<dir>` が必要（結果もそこに書く）。
`/dev/uinput` に書けること（`input` グループ）が前提。
