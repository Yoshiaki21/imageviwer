//! Decode-only benchmark for JPEG XL, run as an ignored test because a binary
//! crate's `examples/` cannot reach `media`:
//!
//! ```sh
//! JXL_BENCH_DIR=/path/to/jxl-set cargo test --release -- --ignored --nocapture jxl_bench
//! ```
//!
//! Each `*.jxl` in the folder is decoded 2 times to warm up, then 10 times
//! timed; the whole of [`decode`] is measured (reading, decoding, BGRA). The
//! mean of each channel is printed too, so a change that alters the pixels
//! (not just the speed) shows up. `tools/jxl-bench/make_jxl_set.sh` builds a
//! matching folder.

use std::path::PathBuf;
use std::time::{Duration, Instant};

use super::decode;

const WARMUP: usize = 2;
const RUNS: usize = 10;

#[test]
#[ignore = "benchmark; needs JXL_BENCH_DIR"]
fn jxl_bench() {
    let dir =
        std::env::var_os("JXL_BENCH_DIR").expect("set JXL_BENCH_DIR to a folder of .jxl files");
    let mut files: Vec<PathBuf> = std::fs::read_dir(&dir)
        .expect("reading JXL_BENCH_DIR")
        .map(|entry| entry.expect("listing JXL_BENCH_DIR").path())
        .filter(|path| path.extension().is_some_and(|ext| ext == "jxl"))
        .collect();
    files.sort();
    assert!(
        !files.is_empty(),
        "no .jxl files in {}",
        PathBuf::from(dir).display()
    );

    println!("| file | size | median ms | min ms | mean B,G,R,A |");
    println!("|---|---|---:|---:|---|");
    for path in &files {
        let mut decoded = None;
        for _ in 0..WARMUP {
            decoded = Some(decode(path).expect("decodes"));
        }
        let mut times: Vec<Duration> = (0..RUNS)
            .map(|_| {
                let start = Instant::now();
                let image = decode(path).expect("decodes");
                let elapsed = start.elapsed();
                drop(image);
                elapsed
            })
            .collect();
        times.sort();
        let image = decoded.expect("warmed up");
        let ms = |d: Duration| d.as_secs_f64() * 1000.0;
        println!(
            "| {} | {}x{} | {:.1} | {:.1} | {} |",
            path.file_name().unwrap().to_string_lossy(),
            image.width(),
            image.height(),
            ms(times[RUNS / 2]),
            ms(times[0]),
            channel_means(image.bgra.as_raw()),
        );
    }
}

fn channel_means(bgra: &[u8]) -> String {
    let mut sums = [0u64; 4];
    for pixel in bgra.as_chunks::<4>().0 {
        for (sum, &value) in sums.iter_mut().zip(pixel) {
            *sum += u64::from(value);
        }
    }
    let pixels = (bgra.len() / 4).max(1) as f64;
    sums.map(|sum| format!("{:.1}", sum as f64 / pixels))
        .join(",")
}
