# 指示書: JPEG XL デコードの高速化（jxl-rs 0.8.0 のまま）

> 対象リポジトリ: `Yoshiaki21/imageviwer`
> このファイルは `docs/jxl-speedup-plan.md` に置き、Claude Code に「`docs/jxl-speedup-plan.md` に従って Phase 0 から進めて」と指示して使う。

---

## 0. 前提と目的

### 目的
JPEG XL 画像を表示するまでの時間（デコード時間）を短くする。**メモリ使用量が増えるのは構わない。**
デコーダは **jxl-rs（クレート `jxl`）0.8.0 のまま**とし、別のデコーダ（jxl-oxide、libjxl 系、zenjxl-decoder など）には乗り換えない。

### 現状（調査済み。着手前に自分でも確認すること）
- `src/media/jxl.rs` は `jxl-image-rs-integration 0.8`（`image` 用のアダプタ）を通してデコードしている。
- このアダプタの中身（`jxl-image-rs-integration-0.8.0/src/lib.rs`）では `decoder.process(input, buffers, None)` となっていて、**`parallel_runner` に常に `None` を渡している**。つまり **1 枚の画像のデコードは常にシングルスレッド**。← 一番のボトルネック
- アダプタの出力は `Rgb8` / `Rgba8` / `L8` / `Rgb16` / `Rgba32F` など。その後に `DecodedImage::from_dynamic()` で
  1. `into_rgba8()`（RGB→RGBA の確保とコピー、16bit/float→8bit への変換）
  2. 全画素の R と B の入れ替え（`pixel.swap(0, 2)`）
  を行っている。jxl-rs は `JxlColorType::Bgra` と `JxlDataFormat::U8` を直接出力できるので、**この 2 段階はどちらも不要にできる**。
- 先読み（`src/prefetch.rs`）は、gpui の `background_executor` で**最大 `default_parallelism()` 枚（コア数−1、上限 4）を同時に**デコードしている。1 枚の中の並列化を加えると、これと CPU を取り合う点に注意。
- `rayon` は依存ツリーの中（gpui 経由）に既にあり、`Cargo.lock` に載っている。直接の依存に加えてもビルドが増えることはほぼない。

### jxl-rs 0.8.0 の API の要点（`~/.cargo/registry/src/*/jxl-0.8.0/src/api/` で確認できる）
- `JxlDecoder::new(JxlDecoderOptions)` → `process(&mut input, buffers: Option<&mut [JxlOutputBuffer]>, parallel_runner: Option<&mut dyn JxlParallelRunner>) -> Result<Event>`
- `Event`: `NeedMoreInput { size_hint }` / `BasicInfo` / `FrameHeader` / `FrameComplete { has_more_frames }` / `Complete`
- `JxlBitstreamInput` は `&[u8]` と `BufReader<R: Read + Seek>` に実装されている
- `JxlParallelRunner` トレイト
  ```rust
  fn run(&mut self, num: usize, fun: &JxlParallelRunnerFun<'_>) -> Result<()>;   // 必須
  fn num_threads(&self) -> usize;                                                // 必須（ヒント）
  fn run_ordered(&mut self, num, max_threads: Option<usize>, fun) -> Result<()>; // 既定実装あり
  // JxlParallelRunnerFun<'a> = dyn Fn(usize) -> Result<()> + Sync + 'a
  ```
  jxl-rs の内部は `run_ordered` だけを呼ぶ（`SequentialRunner` のコメントを参照）。既定の `run_ordered` は `min(num_threads, num, max_threads)` 個のタスクを `run` で起動し、各タスクがアトミックカウンタで仕事を取っていく。**`run` の各 `fun(i)` は互いを待ってはいけない。**
- `JxlDecoder::reset()`: デコーダを使い回す（バッファリサイクラとスクラッチ領域を保ったまま）
- `JxlDecoderOptions`: `adjust_orientation`（既定 `true`）、`high_precision`（既定 `false`。`false` のままにする）など

### ソースで確認済みの事項（2026-12-01 の検討）
- jxl-rs の並列化は `run_ordered` の 4 か所（LF グループのデコード、適応 LF 平滑化、描画、LF プレビュー）。
  描画は「完全な 256×256 グループ 1 つ ≒ 1 スレッド」まで使うので、24MP（約 370 グループ）なら 32 スレッドでも余る。
- `Bgra` は保存段階でチャンネルの添字を入れ替えるだけ（追加コストなし）。アルファのない画像に `Bgra` を指定すると
  `fill_opaque_alpha` で A=255 が埋まる。
- **グレースケール画像に `Bgra` を指定すると失敗する見込みが高い**（`frame/render.rs` はカラー出力を常に `[0,1,2]` の
  チャンネルから取り、グレーを 3 チャンネルへ広げる処理がない）。グレースケールの展開経路は必要になる前提で作る。
- アダプタはビット深度が Float の画像に `F32` を要求する。jxl-rs は float 出力の既定の出力色空間を**リニア sRGB** にするため、
  その後の `into_rgba8()` で**暗く表示されている**はず。U8 出力にすると sRGB になり、これが直る（挙動の修正として記録する）。
- `jxl_simd` は `is_x86_feature_detected` で実行時に使い分けている → `target-cpu=native` は不要。
- 0.8.0 には出力の色空間を**設定する** API がない（`output_color_profile()` は読み取りのみ）。§8 はこれで調査済み。
- `reset()` は `pixel_format` も消す（`set_pixel_format` は画像ごとに必要）。
- `JxlDecoderOptions::default()` の `sample_limit` は `None`。今のアダプタ経由のデコードにもサイズの上限はない。
- 2026-12-01 の時点で crates.io の最新は `jxl` / `jxl-image-rs-integration` とも 0.8.0。

---

## 1. 作業ルール

- **Phase ごとに 1 コミット**。各 Phase の最後に「計測結果（前後の比較）」をコミットメッセージか `docs/jxl-speedup-results.md` に残す。
- **効果がない（±5% 以内）か遅くなった変更は採用しない**。元に戻し、試した内容と結果だけを結果ファイルに残す。
  ただし **Phase 1 と Phase 2 はまとめて採否を判断する**（Phase 1 は単体の効果が小さい見込みだが、Phase 2 の前提になるため）。
- 既存のテスト（`cargo test`）は全 Phase で通ること。特に `src/media/mod.rs` の JPEG XL のテスト（サイズ、アルファ、壊れたファイル、途中で切れたファイル、存在しないファイル、拡張子だけ jxl の PNG）。
- 表示結果を変えない。向きの補正、アルファ、アニメーションは 1 フレーム目のみ、エラー時の `Missing` / `Unusable` の区別（`media::is_missing()`）は今の挙動を保つ。
- `jxl` は `=0.8.0` に固定する。git の main（縮小デコードや範囲指定がある版）には**上げない**（§9 で扱う）。
- 終わったら `CLAUDE.md` の「2. 技術スタック」「3. Critical Paths」「6. 既知の制約」を更新する（自己更新ルールに従う）。

---

## Phase 0: 計測の土台を作る（コードの最適化はしない）

### 0-1. テスト画像を用意する
`tools/jxl-bench/make_jxl_set.sh <DIR>` を作る（ImageMagick と `cjxl` を使う。`tools/migration-bench/make_set.sh` を参考に、seed 固定）。最低限、次の種類を含めること。

| ファイル | 作り方の例 | 目的 |
|---|---|---|
| `lossy_24mp.jxl` | 6000×4000、`cjxl -d 1` | 一般的な写真（VarDCT） |
| `lossy_8mp.jxl` | 3840×2160、`cjxl -d 1` | 4K |
| `lossless_8mp.jxl` | 3840×2160、`cjxl -d 0` | Modular（可逆） |
| `lossless_fast.jxl` | 3840×2160、`cjxl -d 0 -e 1` | fast lossless 経路 |
| `alpha_8mp.jxl` | RGBA、`cjxl -d 1` | アルファ付き |
| `hdr16_8mp.jxl` | 16bit PNG から `cjxl -d 1` | 16bit → 8bit 変換の経路 |
| `gray_8mp.jxl` | グレースケール | グレースケールの経路 |
| `progressive.jxl` | `cjxl -d 1 -p` | プログレッシブ |

### 0-2. デコード単体のベンチマーク
バイナリクレートなので `examples/` からは `src/media` を参照できない。代わりに **`#[ignore]` 付きのテスト**として `src/media/jxl.rs`（または `src/media/bench.rs`）に作る。

- 環境変数 `JXL_BENCH_DIR` のフォルダ内の `*.jxl` を、それぞれ **ウォームアップ 2 回＋計測 10 回**デコードし、**中央値と最小値（ms）**を表にして出す。
- 計るのは `media::decode(path)` 全体（ファイルの読み込み＋デコード＋BGRA にするまで）。
- 実行方法:
  ```sh
  JXL_BENCH_DIR=/path/to/set cargo test --release -- --ignored --nocapture jxl_bench
  ```
- `[profile.test]` は release と同じ最適化になるよう、`cargo test --release` を使う。

### 0-3. 実際の操作での計測
既存の `--features perf-log` と `tools/migration-bench/drive.py`（起動、→ 10 回、ズーム/パン）を、JPEG XL だけのフォルダで実行できるようにする（必要なら `make_set.sh` に JPEG XL だけの画像セットを作るオプションを足す）。
- 「起動〜最初の表示」も必ず見る。起動・関連付け・↑↓ の最初の 1 枚は UI スレッドで同期デコードするので、体感で一番効くのはここ。
- → の間隔を変えられるようにする（ゆっくり見る場合と、先読みが追いつかない速さで押す場合を Phase 2 で比べるため）。

### 0-4. 基準値を記録する
`docs/jxl-speedup-results.md` を作り、**Phase 0 の時点の数値（基準値）**を記録する。CPU 名、コア数、OS（Windows / Manjaro）も書く。

**完了条件**: 基準値の表ができている。コードの挙動は変わっていない。

---

## Phase 1: アダプタをやめ、jxl-rs の API を直接使う（BGRA8 を直接出力）

### 変更内容
1. `Cargo.toml`
   ```toml
   # jxl-image-rs-integration を削除し、jxl-rs 本体を直接使う
   jxl = { version = "=0.8.0" }
   ```
2. `src/media/mod.rs` に、BGRA の生バイト列から直接作るコンストラクタを足す（変換も入れ替えもしない）。
   ```rust
   /// jxl-rs のように最初から BGRA8 で出力できるデコーダ用。変換もチャンネルの入れ替えも行わない
   fn from_bgra(width: u32, height: u32, bgra: Vec<u8>) -> Result<Self> { ... RgbaImage::from_raw ... }
   ```
3. `src/media/jxl.rs` を書き直す。
   - ファイルは `std::fs::read` で**全部メモリに読み込み**、`&[u8]` を入力にする（メモリが増えるのは構わない。`BufReader` での小分けの読み込みを省く）。`File::open` / `read` の `NotFound` が `is_missing()` で判定できることを保つ。
   - `JxlDecoderOptions::default()`（`adjust_orientation = true`、`high_precision = false`）
   - `BasicInfo` を受け取ったら `set_pixel_format` で
     - `color_type: JxlColorType::Bgra`
     - `color_data_format: Some(JxlDataFormat::U8 { bit_depth: 8 })`
     - `extra_channel_format`: アルファは color に含まれるので、ほかの extra channel は**すべて `None`（出力しない）**
   - 出力バッファは `vec![0u8; w * h * 4]`、`JxlOutputBuffer::new(&mut buf, h, w * 4)`
   - `FrameComplete` が来たら終了（1 フレーム目だけ）。入力の終わりで `NeedMoreInput` が来たら「途中で切れている」エラーにする。
   - `sample_limit` は**設定しない**（`None` のまま）。今はサイズの上限がなく、上限を足すと今表示できる巨大な画像が表示できなくなって「表示結果を変えない」に反するため。必要なら別タスクにする。
4. **必ず確かめること**（テストを足す）
   - アルファのない RGB 画像で `Bgra` を指定したとき、A が 255 で埋まるか
   - グレースケール画像（アルファあり・なし）。`Bgra` は失敗する見込みが高いので、グレースケールのときは `Grayscale` / `GrayscaleAlpha` + U8 で出力して BGRA に展開する経路を作る（先に `Bgra` を試し、本当に失敗するかはテストで確かめて結果ファイルに書く）
   - ビット深度が Float の画像が sRGB で（暗くならずに）表示されること。アダプタ経由との差は「修正」として結果ファイルに記録する
   - 16bit の画像が 8bit で出力されること（jxl-rs は 8bit 出力でディザをかけるので、従来の `into_rgba8()` の丸めとは画素値が少し違ってよい）
   - 既存のテストがすべて通ること

### 期待する効果
`into_rgba8()` の確保とコピー、R/B の入れ替え、16bit の中間バッファがなくなる。単純に大きな画像ほど効く。

**計測**: Phase 0 のベンチマークで前後を比べ、結果ファイルに追記する。

---

## Phase 2: rayon の ParallelRunner を実装して 1 枚を並列にデコードする（本命）

### 変更内容
1. `Cargo.toml` に `rayon = "1"` を追加する（`Cargo.lock` にある版と同じものに合わせる）。
2. `src/media/jxl_runner.rs`（新規）
   ```rust
   use std::sync::OnceLock;
   use jxl::api::{JxlParallelRunner, JxlParallelRunnerFun};
   use rayon::prelude::*;

   /// JPEG XL のデコード専用の rayon プール。gpui のバックグラウンドスレッドとは別に持つ
   static POOL: OnceLock<rayon::ThreadPool> = OnceLock::new();

   fn pool() -> &'static rayon::ThreadPool {
       POOL.get_or_init(|| {
           rayon::ThreadPoolBuilder::new()
               .num_threads(jxl_threads())          // 設定値。既定はコア数−1
               .thread_name(|i| format!("jxl-{i}"))
               .build()
               .expect("jxl thread pool")
       })
   }

   pub struct RayonRunner;

   impl JxlParallelRunner for RayonRunner {
       // fun(i) を 0..num について並列に実行する。順序の保証は不要、fun 同士は互いを待たない
       fn run(&mut self, num: usize, fun: &JxlParallelRunnerFun<'_>) -> jxl::error::Result<()> {
           pool().install(|| (0..num).into_par_iter().try_for_each(|i| fun(i)))
       }
       fn num_threads(&self) -> usize {
           pool().current_num_threads()
       }
   }
   ```
   - `run_ordered` は既定の実装のままにする（独自に実装するのは、計測して必要と分かった場合だけ）。
   - `jxl::error::Error` が `Send` でないために `try_for_each` がコンパイルできない場合は、`Mutex<Option<Error>>` に最初のエラーを入れる形に書き換える。
3. `src/media/jxl.rs` の `process(...)` の呼び出しすべてに `Some(&mut RayonRunner)` を渡す。
4. スレッド数は、計測中は環境変数（例: `IMAGEVIEWER_JXL_THREADS`）で切り替える。`config.toml` の項目（`[decode] jxl_threads`）は、
   **計測でマシンによって最適値が違うと分かった場合だけ**足す（CLAUDE.md §4「先回りして抽象化しない」）。足すなら `src/config.rs` と手書きの書き出し処理の両方に。

### 先読みとの取り合いを計測で決める
1 枚を並列にデコードすると、先読みの同時デコード数（`default_parallelism()`、最大 4）と CPU を取り合う。次の組み合わせを計測し、**「→ キーを押してから表示まで」の時間（perf-log）**が一番短いものを既定値にする。

| ケース | jxl のスレッド数 | 先読みの同時数 |
|---|---|---|
| A（現状） | 1（runner なし） | 現状のまま |
| B | コア数−1 | 現状のまま |
| C | コア数−1 | 2 |
| D | コア数−1 | 1 |
| E | コア数/2 | 2 |

- 連続して → を押したとき（先読みが追いつかない状態）と、1 枚ずつゆっくり見るとき（先読みが間に合う状態）の両方を見る。
- 結果によっては Phase 3 に進む。

**計測**: ベンチマーク（単体）と perf-log（操作）の両方。結果ファイルに表で追記する。

---

## Phase 3（Phase 2 の結果次第）: 今表示したい画像を優先する

Phase 2 で「先読みが表示待ちの画像の邪魔をしている」と分かった場合だけ行う。判断は Phase 2 のケース B（先読み 4 並行 × プール全スレッド）で、
表示待ちの画像のデコードが単体のベンチより明らかに遅れるかどうかで決める。

- `prefetch::decode` に優先度（`Urgent` = カーソル位置の画像で、表示を待っている / `Background` = 先読み）を渡せるようにする。
- `Urgent` は rayon プールを全部使う。`Background` は `None`（シングルスレッド）か、スレッド数を絞った小さい別プールを使う。
- 判定は `viewer.rs` の `schedule_decodes()` と `Prefetcher::next_to_decode()` で、「今の `cursor` の画像か」で決める。
- すでに走っているデコードの優先度を途中で変える必要はない（シンプルさを優先）。

**計測**: Phase 2 と同じ。効果がなければ採用しない。

---

## Phase 4: ビルド設定

`Cargo.toml` の `[profile.release]` で次を順に試し、それぞれ計測する。

```toml
[profile.release]
opt-level = 3
lto = "fat"          # クレートをまたいだインライン化（jxl_simd / jxl_transforms まで含めて最適化）
codegen-units = 1
```

- `lto = "thin"` と `"fat"` を比べる。gpui ごと LTO がかかるのでビルド時間も記録する。
- **`panic = "abort"` は試さない。** 壊れたファイルでデコーダがパニックしたとき、unwind ならバックグラウンドのスレッドだけで
  済む可能性があるが、abort ではアプリごと落ちて「壊れた画像は握りつぶす」（仕様 §8）に反するおそれがあるため。
- **SIMD**: 確認済み。`jxl_simd` は実行時に使い分けているので `target-cpu=native` は不要。
- **PGO**: やるとしても任意。手順を README に書くだけでよい。

**計測**: ベンチマークで前後を比べる。ビルド時間が大きく増える場合は、その旨も結果ファイルに書く。

---

## Phase 5: デコーダの使い回し → **行わない**

- 検討の結果、見送る。中断できないデコードが最大 4 本並行する今の構成では、スレッドごとにデコーダを持つと管理が面倒になる。
  また、デコーダを作るコストはデコード本体に比べて無視できる見込み。`reset()` は `pixel_format` も消すことは確認済み。
- 将来、小さい画像の多いフォルダで遅いと分かった場合にだけ再検討する。

---

## 6. 最終的な完了条件

- `docs/jxl-speedup-results.md` に Phase 0〜4 の計測結果（採用した変更と、採用しなかった変更とその理由）がある。
- 24MP の非可逆画像（`lossy_24mp.jxl`）のデコード時間の中央値が、基準値より短くなっている（目標: **1/3 以下**）。
- `cargo test` と `cargo clippy --all-targets`（警告なし）が通る。Windows と Manjaro の両方でビルドが通る。
- `CLAUDE.md` が更新されている。
  - 技術スタック: `jxl-image-rs-integration` → `jxl =0.8.0` を直接使用、`rayon` を JPEG XL の並列デコードに使用（理由も一言）
  - Critical Paths: `src/media/jxl.rs`、`src/media/jxl_runner.rs`、ベンチマークの場所と実行方法
  - 既知の制約: スレッド数の設定、先読みとの取り合いの扱い

---

## 7. やらないこと

- jxl-rs 以外のデコーダへの乗り換え
- `jxl` を git の main に上げること
- 表示の仕様（向き、アルファ、アニメーション、エラー表示）の変更
- 先読みのアルゴリズム（何枚先まで、いつ捨てるか）の変更。Phase 3 の優先度の受け渡し以外は触らない

---

## 8. 参考: 今回は範囲外だが、ついでに直せること

CLAUDE.md の §2 に「出力の色空間を指定する API が無いので、埋め込みプロファイルが sRGB 以外の可逆画像はそのまま 8bit に丸めて表示する」とある。
→ **調査済み: 0.8.0 には出力の色空間を設定する API はない**（`output_color_profile()` は読み取りのみ）。CLAUDE.md の記述は正しいまま。
ただし Phase 1 で、Float の画像がリニア sRGB で出力されて暗くなる問題（上の「ソースで確認済みの事項」）は直る。

---

## 9. 将来のタスク（メモ）

jxl-rs の main ブランチには、2026 年 11 月の時点で 0.8.0 に入っていない次の機能がある。0.9 がリリースされたら別タスクで検討する。

- **縮小デコード**（API と CLI に公開済み）: 画面より大きい画像を、最初から縮小した解像度でデコードする → 大きい画像の表示と先読みが大幅に速くなり、メモリも減る
- **範囲指定デコード**（`JxlDecoder::set_crop_region`）: 拡大表示のとき、見えている範囲だけを等倍でデコードする
- 11 月下旬の高速化（大きな IDCT でのスクラッチバッファの再利用、LZ77 コピーの最適化、fast lossless の高速化など）
