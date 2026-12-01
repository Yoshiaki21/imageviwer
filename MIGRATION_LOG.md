# gpui-kit 0.6.6 → 0.11.0 移行ログ

手順は `MIGRATION_gpui-kit_0.6_to_0.11.md`。ブランチ `chore/gpui-kit-0.11`。

## 計測環境

- Linux: Manjaro（kernel 6.18.63）/ KDE Plasma Wayland / 32 スレッド
- rustc 1.100.0 / cargo 1.100.0
- Windows: このマシンでは実行できないため、各段階の G1〜G5 は **要手動確認**（下記「Windows での手順」）

## G4・G5 の方法（Linux）

スクリプトは `tools/migration-bench/`（使い方は同ディレクトリの README）。`/dev/uinput` で実際のキー・マウス入力を送る。

- exe は `cargo build --release --features perf-log` のもの。perf-log の行は verbose なしでも `viewer.log` に出る
- 計測フォルダ: `make_set.sh` で作る 50 枚（`写真フォルダ/画像_001〜050`。i%5 が 0,1 → JPEG 6000×4000、
  2,3 → PNG 4000×3000、4 → JPEG XL 4000×3000。seed 固定）
- 自動テスト中に画面がスリープすると入力が届かなくなるので、`systemd-inhibit --what=idle:sleep` の下で流す
- G5（`drive.py`、3 回）: 1 回ごとに `画像_001.jpg` で起動 → → を 1 秒間隔で 10 回 → Enter でフルスクリーン →
  Ctrl+ホイール上 5 ノッチ → 3 秒ドラッグ → Ctrl+ホイール下でフィットに戻す
  - 起動: `startup to first image painted` の中央値
  - 切替: 各回 10 回の `image switch` の中央値の、3 回分の中央値（1 秒間隔なので先読み済みの画像への切替）
  - ズーム中フレーム: 各回の `zoom/pan frames` の avg・max の中央値。「`render()` の開始〜その描画フレームの paint」
    の CPU 時間で、GPU の提示待ちは含まない
  - 起動時間は回によって ±50ms ほどぶれる（187〜272ms を観測）。この幅を超える悪化を「明確な悪化」とみなす
- G4（`g4.py`）: 3 つの兄弟フォルダ（日本語名）で、キー・クリック・ホイール・ズーム・ドラッグ・フルスクリーン・
  ↑↓・R・F5・Delete・Meta+右ドラッグでのリサイズ・Ctrl+Q を操作し、debug ログで各操作の結果を確かめる。
  スクリーンショットで見た目も確認する。Delete でゴミ箱に入れたテスト用ファイルは、終わったらゴミ箱から消す
- X11: KDE は Wayland セッションのため、`G4_X11=1`（`WAYLAND_DISPLAY` を外して XWayland 上で X11 バックエンドを使う）で代用する

### 自動化できない・していない G4 項目

- リサイズ中のちらつき: スクリーンショットではフレーム単位のちらつきを見られない。リサイズ後の表示崩れだけを確認する
- 実 X11 セッション: 上の XWayland で代用
- Windows の全項目: 下記の手順で **要手動確認**

## Windows での手順（要手動確認・各段階共通）

1. その段階のコミット（`migration/stage-N` タグ）をチェックアウト
2. `cargo build` / `cargo build --release` / `cargo clippy --all-targets -- -D warnings` / `cargo test`
3. `cargo build --release --features perf-log` の exe を別フォルダにコピーし、上と同じ計測フォルダ（`make_set.sh` は
   ImageMagick と cjxl が要るので、Linux で作ったものをコピーしてよい）で G4 と G5 を行う

## 性能表（Linux / KDE Wayland、中央値）

| 段階 | gpui-kit | 起動 (ms) | 切替 (ms) | ズーム中フレーム 平均 / 最大 (ms) |
|---|---|---|---|---|
| 0 | 0.6.6 | 262.9（271.6 / 262.9 / 231.6） | 6.30（5.60 / 6.30 / 6.55） | 0.27 / 0.56 |
| 1 | 0.7.3 | 259.5（259.5 / 242.4 / 264.4） | 7.15（8.15 / 6.35 / 7.15） | 0.17 / 0.41 |
| 2 | 0.8.1 | 260.9（268.5 / 260.9 / 249.1） | 5.95（5.75 / 6.40 / 5.95） | 0.31 / 0.63 |
| 3 | 0.9.1 | 262.1（262.1 / 263.8 / 240.2） | 6.15（7.10 / 6.15 / 6.05） | 0.32 / 0.56 |
| 4 | 0.10.0 | 256.9（265.5 / 227.4 / 256.9） | 6.85（6.00 / 6.90 / 6.85） | 0.19 / 0.62 |
| 5 | 0.11.0 | 251.8（283.2 / 238.0 / 251.8） | 6.80（7.10 / 6.30 / 6.80） | 0.20 / 0.52 |
| 8 | 0.12.0 | 235.0（234.2 / 235.0 / 262.4） | 6.65（6.45 / 6.80 / 6.65） | 0.15 / 0.46 |

---

## Stage 0: 準備（gpui-kit 0.6.6 のまま）

- 解決後の版: gpui-kit 0.6.6 / gpui-component 0.6.6 / gpui-base 0.6.6 / gpui-pre 0.3.6
- 修正内容:
  - `Cargo.toml`: feature `perf-log` を追加（既定は無効）
  - `src/perf.rs`（新規）: 起動・切替・ズーム中フレームの計測。無効時は空の関数
  - `src/viewer.rs`: 切替の要求（`step_image` / `step_folder` / `show_random_image`）、画像の差し替え
    （`show` / `content_changed`）、`render` に計測点を追加
  - `src/main.rs`: 起動時刻の記録
  - `src/logging.rs`: perf-log 有効時のみ `imageviewer::perf` の Info を通す（release の既定は Warn 以上だけのため）
  - `CLAUDE.md`: Critical Paths とコマンドに追記
  - `tools/migration-bench/`（新規）: G4・G5 を uinput で自動化するスクリプト
- G1: OK（debug / release とも）
- G2: OK。`cargo clippy --all-targets -- -D warnings` の既存警告は **0 件**（`--features perf-log` でも 0 件）
- G3: OK（104 passed。zune-jpegxl を使う JPEG XL のテストを含む）
- G4: Wayland 23/23 OK。X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目が効かない。下記）。
  Windows 11 項目は要手動確認
- G5: 起動 262.9 ms / 切替 6.30 ms / フレーム 平均 0.27 ms 最大 0.56 ms（これが基準値）
- 想定外の事象・判断保留事項:
  - crates.io には gpui-kit **0.12.0** が既に出ている。指示書どおり 0.11 までとする
  - jxl-rs（`jxl` / `jxl-image-rs-integration`）は 0.8.0 が最新のまま。更新不要
  - **X11 バックエンドでは、Ctrl なしホイールの最初の 1 ノッチが捨てられる**（2 ノッチ目からは 1 ノッチ = 1 枚）。
    Wayland は 1 ノッチ目から効く。版を上げる前からの挙動で、gpui の X11 実装が最初のスクロールを
    基準値として扱うためと見られる。各段階で `wheelprobe.py ... x11` を流し、変化がないかを見る
  - 終了時の `window not found` の ERROR（CLAUDE.md §6）は、今回の Ctrl+Q・SIGTERM のどちらでも出なかった
  - `tools/migration-bench/` を追加（G4・G5 の自動化スクリプト）

### 影響しそうな API の使用箇所

```
src/viewer.rs:50-60   KeyBinding::new("right" など, ...)    — 文字列リテラルのみ（設定ファイルからの動的割り当てなし）→ 段階2 の &'static str 化は影響なしの見込み
src/viewer.rs:549     ScrollWheelEvent（on_scroll_wheel）   — 段階2 の ScrollWheel → Scroll 改名の影響候補
src/viewer.rs:566     ScrollWheelEvent（zoom_by_wheel）
src/viewer.rs:1019    impl Render ... -> impl IntoElement   — 通常の Render。自前の Element 実装はなし
src/main.rs:30        use gpui_kit::component::Root
src/main.rs:90        cx.open_window(options, ...)         — 段階1 の gpui_kit::open_window / WindowExt 移行の対象
src/main.rs:103       Root::new(view, window, cx)
src/main.rs:150       WindowHandle<Root>
src/main.rs:230       Bounds::centered(None, size, cx)     — 段階5 の WindowBounds::centered の変更が Bounds::centered にも及ぶか確認する
```

該当なし: `Modifiers::secondary` / `Keystroke::parse` / `unparse` / `impl Element for` / `Path<` /
`WindowBounds::centered`（`Bounds::centered` は上記）/ `FillOptions` / `text_system` / `Theme {` / `TooltipRequest`。
gpui-component のコンポーネントは `Root` 以外使っていない（DatePicker / Chart / TextView / Textarea なども未使用）。

---

## Stage 1: gpui-kit 0.6.6 → 0.7.3

- 解決後の版: gpui-kit 0.7.3 / gpui-component 0.7.3 / gpui-base 0.7.3 / gpui-pre 0.3.9
- 修正内容:
  - `Cargo.toml`: `gpui-kit = "=0.7.3"`
  - `src/main.rs`: `cx.open_window` + `Root::new` を `gpui_kit::open_window` に置き換え、
    `WindowHandle<Root>` を `AnyWindowHandle` に — 0.7 で推奨されるウィンドウ起動の API に合わせるため。
    旧コードも 0.7.3 でそのままビルドでき、警告も出なかった（`component::Root` は `gpui_base::Root` の再エクスポートで、
    `open_window` も中で同じ Root を組み立てる）。`gpui_kit::init(cx)` はウィンドウを開く前に呼んでおり、位置の変更は不要
  - DatePicker / Plot / Chart / TooltipRequest / TextView は未使用のため対象外
- G1〜G3: OK（clippy 警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。Stage 0 と同じ）。Windows は要手動確認
- G5: 起動 259.5 ms / 切替 7.15 ms / フレーム 平均 0.17 ms 最大 0.41 ms
  （基準値との差: 起動 −3.4 ms、切替 +0.85 ms、フレーム 平均 −0.10 ms 最大 −0.15 ms。悪化なし）
- 想定外の事象・判断保留事項: なし。`cargo update -p gpui-kit` で、gpui の推移的依存 57 クレートが Cargo.lock から消え
  （bindgen・tracing-subscriber・x11-clipboard・gpui-pre-perf など）、3 クレート（objc2-core-services・objc2-security・similar）が増えた

---

## Stage 2: gpui-kit 0.7.3 → 0.8.1

- 解決後の版: gpui-kit 0.8.1 / gpui-component 0.8.1 / gpui-base 0.8.1 / gpui-pre 0.3.10
- 修正内容:
  - `Cargo.toml`: `gpui-kit = "=0.8.1"`
  - `src/viewer.rs`: `ScrollWheelEvent` → `ScrollEvent`、`.on_scroll_wheel(...)` → `.on_scroll(...)` — 0.8.1 で非推奨になったため
    （型は改名のみで、フィールドに `source: ScrollSource` が増えただけ）。自前のメソッド名 `on_scroll_wheel` はそのまま
  - `Modifiers::secondary` / `Keystroke::parse` / `unparse` は未使用。`KeyBinding::new` は文字列リテラルだけなので修正不要
- G1〜G3: OK（警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。Stage 0 と同じ）。Windows は要手動確認
  - 重点確認のホイール: wheelprobe は Wayland 1 ノッチ = 1 枚、X11 は 2 ノッチ目から 1 ノッチ = 1 枚で Stage 0 と同じ。
    Ctrl+ホイール 5 ノッチ後のスクリーンショットは Stage 1 と拡大率・位置が同じ（方向・感度に変化なし）。
    トラックパッドはこのマシンに無いため未確認
- G5: 起動 260.9 ms / 切替 5.95 ms / フレーム 平均 0.31 ms 最大 0.63 ms（基準値との差: 起動 −2.0、切替 −0.35、
  平均 +0.04、最大 +0.07。悪化なし）
- 想定外の事象・判断保留事項:
  - 10:47:08 にディスプレイ（DP-1）の接続が切れ、KWin の出力が 0 になった。それ以降は Stage 1 の exe でも入力が
    ウィンドウに届かない。X11 の G4 と wheelprobe は、ディスプレイの復帰後に `systemd-inhibit --what=idle:sleep` の下でやり直した（上の結果）
  - 新しい WARN: `gpui::text_system - failed to load font ".SystemUIFont"`（起動時に 1 行）。キャプションの文字は
    スクリーンショットで Stage 1 と見分けがつかない（代替フォントで表示されている）

---

## Stage 3: gpui-kit 0.8.1 → 0.9.1

- 解決後の版: gpui-kit 0.9.1 / gpui-component 0.9.1 / gpui-base 0.9.1 / gpui-pre 0.3.12
- 修正内容:
  - `Cargo.toml`: `gpui-kit = "=0.9.1"`
  - `Cargo.lock`: `cargo update -p rustls-webpki` で rustls-webpki 0.103.15 → **0.103.17** — 下記のセキュリティ参照
  - ソースの修正なし（`Theme { .. }` リテラル・`text_system`・テストでの実時間 sleep・`DisplayMap` は未使用）
- G1〜G3: OK（警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。Stage 0 と同じ）。Windows は要手動確認
  - 重点確認: キャプションの配色・文字はスクリーンショットで Stage 2 と同じ。フェード（`with_animation`）後に次の表示が正常。
    Linux での終了は Ctrl+Q（終了コード 0）・SIGTERM とも固まらない
- G5: 起動 262.1 ms / 切替 6.15 ms / フレーム 平均 0.32 ms 最大 0.56 ms（基準値との差: 起動 −0.8、切替 −0.15、
  平均 +0.05、最大 ±0。悪化なし）
- セキュリティ:
  - rustls-webpki は gpui-kit-assets → gpui-pre-reqwest → rustls 経由で入る。`webpki-root-certs` は依存ツリーに無い
  - gpui-kit 0.9.1 のリリースノートの「rustls-webpki / webpki-root-certs を CVE 対応版に更新」は gpui-component の
    リポジトリ自身の Cargo.lock の話で、依存する側には伝わらない。`cargo update -p gpui-kit` だけでは 0.103.15 のままだった
  - 0.103.15 は RUSTSEC-2026-0382（2026-10-20「Certificate verification may accept distrusted intermediates」、
    修正版 `>=0.103.16, <0.104.0-alpha.1`）に該当するため、Lock だけ 0.103.17 に上げた
- 想定外の事象・判断保留事項: 上の rustls-webpki の件のみ。`cargo-audit` のインストールは実行環境の権限で拒否されたので、
  アドバイザリは rustsec.org を直接見て確認した

---

## Stage 4: gpui-kit 0.9.1 → 0.10.0

- 解決後の版: gpui-kit 0.10.0 / gpui-component 0.10.0 / gpui-base 0.10.0 / gpui-pre 0.3.12（gpui-pre は変わらず）
- 修正内容:
  - `Cargo.toml`: `gpui-kit = "=0.10.0"`
  - ソースの修正なし（`TextareaMode` / `EditorState` は未使用）
  - `tools/migration-bench/g4.py`: リサイズの判定を「幅か高さのどちらかが変わった」に変更 — KWin はポインタに近い辺・角を
    動かすので、ウィンドウの配置によっては高さだけが変わるため（スクリプト側の不備）
  - `tools/migration-bench/moddrag.py`（新規）: 下記の重点確認用
- G1〜G3: OK（警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。Stage 0 と同じ）。Windows は要手動確認
  - 重点確認（修飾キー付きのドラッグ）: `moddrag.py` で、拡大中に Ctrl / Shift を押したままドラッグし、先にボタンを
    離してから修飾キーを離す → その後の静止クリックがクリックとして扱われる（ドラッグが MouseUp で終わっている）ことを、
    Stage 3 と Stage 4 の exe・Wayland と X11 の全組み合わせで確認（すべて OK。Stage 3 との差なし）
- G5: 起動 256.9 ms / 切替 6.85 ms / フレーム 平均 0.19 ms 最大 0.62 ms（基準値との差: 起動 −6.0、切替 +0.55、
  平均 −0.08、最大 +0.06。悪化なし）
- 想定外の事象・判断保留事項:
  - 1 回目の実行で、G5 の 3 回目と X11 の G4 で **Enter（フルスクリーン）が 1 回ずつアプリに届かなかった**
    （X11 の G4 はそこから連鎖して 6 項目 NG）。Stage 3 と Stage 4 の exe で Enter を 12 回ずつ（Wayland・X11）押す
    確認では 48/48 届き、G4・G5 の再実行でも起きなかったため、一過性のものと判断した。上の結果は再実行のもの
  - 再実行の Wayland の G4 でリサイズが NG になったが、スクリーンショットではリサイズされ画像もフィットし直していた
    （高さだけが 768 → 652 に変わった）。判定を直したスクリプトで Wayland の G4 を流し直し、23/23 OK（1342×888）

---

## Stage 5: gpui-kit 0.10.0 → 0.11.0

- 解決後の版: gpui-kit 0.11.0 / gpui-component 0.11.0 / gpui-base 0.11.0 / gpui-pre 0.3.14
- 修正内容:
  - `Cargo.toml`: `gpui-kit = "=0.11.0"` で検証したあと、指示書どおり `gpui-kit = "0.11"` に戻した
    （`cargo update -p gpui-kit` は「0 packages」で 0.11.0 のまま。0.12.0 は `^0.11` の範囲外）
  - ソースの修正なし: 自前の `Element` 実装・`Path`・`FillOptions`・Calendar / DatePicker / TimeField は未使用。
    `src/main.rs` の `Bounds::centered(None, ..)` は以前から `Option<DisplayId>` を取っており変更不要
  - features は変更していない（既定の `x11` が有効のまま）。Cargo.lock に `gpui-fast*` と `jiff*` が載ったが、
    gpui-fast は任意の依存でビルドには含まれない（`cargo tree -i gpui-fast -e normal` が空）
  - `CLAUDE.md`: 技術スタックの gpui-kit の版と `open_window` の記述、変更履歴を更新
- G1〜G3: OK（`=0.11.0` と `"0.11"` の両方で。警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。Stage 0 と同じ）。Windows は要手動確認
  - wheelprobe・moddrag も Stage 0〜4 と同じ結果
  - 中央配置: 位置の指定が効く X11 で、初回起動（保存済みの位置なし）のウィンドウが Stage 4 と同じ画面中央に出る。
    モニタが 1 枚のためマルチモニタは未確認
- G5: 起動 251.8 ms / 切替 6.80 ms / フレーム 平均 0.20 ms 最大 0.52 ms（基準値との差: 起動 −11.1、切替 +0.50、
  平均 −0.07、最大 −0.04。悪化なし）
- 想定外の事象・判断保留事項: なし（Stage 2 からの `.SystemUIFont` の WARN は引き続き出る。表示への影響なし）

---

## Stage 6（任意）: GPUI Fast バックエンドの評価 — 採用の判断はユーザーが行う

- 構成: `gpui-kit = { version = "0.11", features = ["gpui-fast"] }`（gpui-fast 0.1.19）。評価のあと `Cargo.toml` は
  `gpui-kit = "0.11"` に戻した。有効にすると Cargo.lock の依存の辺が 6 行増える（gpui-fast・gpui-fast-web・zed-scap）が、
  それも Stage 5 の状態に戻した（`cargo build --locked` が通ることを確認）
- ソースの修正なしでビルドできた。G1〜G3: OK（警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。既定のバックエンドと同じ）。
  wheelprobe・moddrag も同じ結果。`.SystemUIFont` の WARN は `gpui::fast::text` から出る
- G5（通常の 3 回）: 起動 276.9 ms（313.1 / 276.9 / 242.2）/ 切替 6.65 ms / フレーム 平均 0.20 ms 最大 0.51 ms
- 既定のバックエンド（Stage 5 の exe）との交互計測（各 5 回、1 回ずつ交互に起動）:

| | 起動 (ms) 中央値（5 回） | 切替 (ms) | ズーム中フレーム 平均 / 最大 (ms) | exe（release + perf-log） |
|---|---|---|---|---|
| 既定（gpui-pre 0.3.14） | 244.6（230.7 / 244.6 / 211.5 / 256.2 / 249.9） | 6.60 | 0.18 / 0.46 | 55.7 MB |
| GPUI Fast 0.1.19 | 242.0（274.3 / 234.6 / 242.0 / 251.8 / 238.9） | 6.60 | 0.20 / 0.75 | 59.2 MB |

- 所見: この計測の範囲では性能差は誤差の内（起動・切替は同等。ズーム中フレームの最大は Fast がやや大きいが、
  どちらも 1 ms 未満）。exe は約 3.5 MB 大きい。GPUI Fast は「notify されていないビューは前フレームを再利用する」
  ので、このアプリのように画面全体を 1 つのビューで描く構成では効果が出にくいと考えられる（推測）
- Windows では未評価（要手動確認）

---

## Stage 7: 仕上げ

### 残っているアドバイザリ（2026-12-01 時点）

`cargo-audit` / `cargo-deny` は入っておらず、インストールは実行環境の権限で拒否された。代わりに Cargo.lock の
レジストリ由来の 824 クレートを OSV（api.osv.dev、RustSec を収録）に照会した。**すべて Stage 0 の Cargo.lock から
既にあったもので、移行で増えたものは無い**（rustls-webpki の RUSTSEC-2026-0382 は Stage 3 で解消済み）。

修正版があるもの（いずれも `Cargo.toml` を変えずに `cargo update` で上がることを dry-run で確認。今回は更新していない）:

| クレート | 版 | アドバイザリ | 修正版 | Linux のビルドに入るか |
|---|---|---|---|---|
| heapless | 0.9.3 | RUSTSEC-2026-0574〜0582（use after free、データ競合など 9 件） | 0.9.4 | 入る |
| rustix | 1.1.5 | RUSTSEC-2026-0486（xattr、長さ 0 のバッファ） | 1.1.6 | 入る |
| url | 2.5.8 | RUSTSEC-2026-0592（入れ子の `blob:` URL の `Url::origin()` でスタックオーバーフロー） | 2.5.9（`--precise` が要る） | 入る（gpui-pre 経由） |
| rustls | 0.23.45 | RUSTSEC-2026-0346〜0349（Debug 出力での秘密の露出、Brotli 展開のメモリ、ECH、鍵交換のダウングレード） | 0.23.46 | 他 OS のみ |
| tokio | 1.53.1 | RUSTSEC-2026-0386（`AsyncFd::new` の I/O safety） | 1.53.3 以降 | 他 OS のみ |
| quinn-proto | 0.11.18 | RUSTSEC-2026-0523 / 0524 | 0.11.19 | ビルドされない |
| quinn-udp | 0.5.15 | RUSTSEC-2026-0538 | 0.5.16 | ビルドされない |

保守終了の通知のみ（修正版なし）: chrono（RUSTSEC-2026-0543。**imageviewer が直接使っている**）、instant、paste、
rustls-pemfile、rustybuzz、ttf-parser、zbus_names、zvariant、zvariant_derive。

このアプリはネットワークに出ないので、rustls・url・quinn の件が実際に問題になる経路はほぼ無いと見ている（推測）。

### まとめ: 性能（Linux / KDE Wayland、中央値）

| | 起動 (ms) | 切替 (ms) | ズーム中フレーム 平均 / 最大 (ms) |
|---|---|---|---|
| Stage 0（gpui-kit 0.6.6） | 262.9 | 6.30 | 0.27 / 0.56 |
| Stage 5（gpui-kit 0.11.0） | 251.8 | 6.80 | 0.20 / 0.52 |
| Stage 6（0.11.0 + GPUI Fast、別の交互計測 5 回） | 242.0（既定 244.6） | 6.60（既定 6.60） | 0.20 / 0.75（既定 0.18 / 0.46） |

- どの段階でも、計測のぶれ（起動で ±50ms）を超える悪化は無い。起動は −11 ms、ズーム中フレームの平均は −0.07 ms と
  わずかに速いが、ぶれの内
- 切替は 1 秒間隔で → を押すので、ほぼ先読み済みの画像への切替（表示までの描画時間）を測っている
- 動作（G4）は全段階で Stage 0 と同じ結果。X11 の「Ctrl なしホイールの 1 ノッチ目が効かない」は移行前からの挙動
- ソースの変更は 2 か所だけ: `gpui_kit::open_window`（Stage 1）と `ScrollEvent` / `on_scroll`（Stage 2）
- **Windows は全段階で未確認（要手動確認）**。手順は冒頭の「Windows での手順」。最終版（0.12.0）は末尾の「Windows での確認」で確認済み

---

## Stage 8（追加）: gpui-kit 0.11.0 → 0.12.0

指示書の範囲外。0.11 への移行のあとに追加で検討した。

- 解決後の版: gpui-kit 0.12.0 / gpui-component 0.12.0 / gpui-base 0.12.0 / gpui-pre 0.3.15（gpui-fast 0.1.20）
- リリースノートの破壊的変更（v0.12.0）と影響:
  - `gpui-pre` が gpui-kit の既定 feature になった（GPUI Fast を使い既定 feature を切るアプリ向け）→ 既定の features のままなので影響なし
  - wasm の `web-threads` が既定 feature に → wasm ではないので影響なし
  - gpui-webview が Wry 0.57.3 に、`PopupMenuItem` にフィールド追加、Textarea の `Extras` → 未使用
- 修正内容:
  - `Cargo.toml`: `=0.12.0` で検証したあと `gpui-kit = "0.12"` に。ソースの修正なし
  - Cargo.lock: AccessKit 0.25.2（Linux では accesskit_unix）・fontdb などが加わり、gif などが外れた
  - `CLAUDE.md`: 技術スタックの版と変更履歴
- G1〜G3: OK（`=0.12.0` と `"0.12"` の両方で。警告 0、104 passed）
- G4: Wayland 23/23 OK、X11（XWayland）22/23（Ctrl なしホイールの 1 ノッチ目。Stage 0 から同じ）。
  wheelprobe・moddrag も同じ。キャプションの見た目と Ctrl+ホイール 5 ノッチ後の画面は Stage 5 と同じ。Windows は要手動確認
- G5: 起動 235.0 ms / 切替 6.65 ms / フレーム 平均 0.15 ms 最大 0.46 ms
  - 0.11.0（Stage 5 の exe）との交互計測（各 5 回）: 起動 242.1 → 232.6 ms、切替 7.00 → 6.30 ms、
    フレーム 平均 0.18 → 0.15 ms・最大 0.46 → 0.48 ms。差は誤差の内で、悪化なし
- アドバイザリ: 版が変わった・新しく入った 52 クレートを OSV に照会し、該当なし。Stage 7 の残りは変わらない
- 想定外の事象・判断保留事項: なし

---

## Windows での確認（gpui-kit 0.12.0、2026-12-01）

最終版（`17c16f4` 時点の 0.12.0）だけを確認した。各段階のコミットは個別に確認していない。

- 環境: Windows 11 Pro 26300 / rustc 1.100.1（MSVC）。4K モニタ（表示スケール 200%）
- **rustc 1.99.1 ではビルドできない**: gpui-pre-macros 0.3.15 が `trim_prefix_suffix`、gpui-pre 0.3.15 が
  もう 1 つ（rust-lang/rust#144426）の 1.99 では不安定な API を使う。1.100 に上げてビルドが通った。
  `Cargo.toml` の `rust-version` を 1.90 → 1.100 に
- G1・G3: `cargo build` / `cargo build --release` / `cargo test`（104 passed）OK
- G2: clippy 1.100 の新しい lint `chunks_exact_to_as_chunks` が `src/ipc/windows.rs`（Windows でだけ
  コンパイルされる）で 1 件 → `as_chunks::<2>()` に直して警告 0。gpui-kit とは無関係（ツールチェーン更新の影響）
- G4: perf-log 付き release の exe を別フォルダにコピーし、`verbose = true`、日本語名の 3 フォルダ
  （`フォルダA〜C/画像_001〜006`、JPEG・PNG 3000×2000、JPEG XL 1600×1200。`make_set.sh` は使わず
  `image` + `zune-jpegxl` で生成）で、computer-use と `SendInput` で実際に操作し、debug ログで確認。すべて OK:
  - 起動・JPEG 表示（日本語パス）、→ で PNG・JPEG XL、←、Enter でフルスクリーン
  - 左クリック 4 分割（右下・左下・右上・左上）、ホイール上下、右クリック（左上は何もしない・右下でランダム）
  - Ctrl+ホイールの拡大・ドラッグでのパン（`zoom/pan frames` が出る）、ドラッグ後にクリック扱いされない、
    Ctrl+ホイール下でフィットに戻る、ダブルクリックでフルスクリーン解除
  - ↓↓（次のフォルダ）、↓（お知らせ）、↑、R、F5、Delete（ゴミ箱へ。ファイルが消える）
  - ウィンドウのリサイズ後の表示と保存（`[window]` が 1285×813 に）、最大化、Esc・Ctrl+Q で終了、
    `[last_opened]` / `[folder_history]` の保存、引数なし起動での復元
  - 多重起動: 2 つ目の起動が名前付きパイプでパスを渡して終了し、既存のウィンドウがその画像に切り替わる
  - computer-use の Ctrl+スクロールは Ctrl が届かず普通のホイールになるので、Ctrl+ホイールは `SendInput` で送った
- Delete 時に gpui-pre が `RefCell already borrowed` を ERROR で 4 行出す（移動・表示は正常）。
  Stage 0（gpui-kit 0.6.6 / gpui-pre 0.3.6）の exe でも同じ操作で 6 行出るので、移行前からの挙動
- 終了時の `window not found`（CLAUDE.md §6）は Windows の 0.12.0 ではログを確かめた 2 回（Ctrl+Q・Esc）とも出なかった
- 性能（参考。計測フォルダが Linux と違うので表とは比べられない）: 起動 191.6 / 199.0 / 271.2 ms、
  切替 2.1〜16.3 ms（先読み済み）・フォルダ移動 18.9〜44.1 ms、ズーム中フレーム 平均 0.21 ms / 最大 0.29 ms
- 未確認: リサイズ中のちらつき（スクリーンショットでは見られない）、G5 の 3 回計測、GPUI Fast（Stage 6）
- ユーザーも Windows の実機で動作を確認した（2026-12-01）
