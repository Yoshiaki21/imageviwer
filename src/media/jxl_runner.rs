//! Spreads one JPEG XL decode over a rayon pool of its own.
//!
//! jxl-rs decodes on the calling thread unless given a parallel runner; with
//! one, it splits LF groups, smoothing and rendering into independent tasks.
//! The pool is separate from GPUI's background executor, which runs several
//! decodes (prefetching) at once and blocks on each of them.

use std::sync::OnceLock;

use jxl::api::{JxlParallelRunner, JxlParallelRunnerFun};
use rayon::prelude::*;

/// Overrides the pool size, for measuring. Unset or 0: cores − 1.
const THREADS_VAR: &str = "IMAGEVIEWER_JXL_THREADS";

static POOL: OnceLock<rayon::ThreadPool> = OnceLock::new();

fn pool() -> &'static rayon::ThreadPool {
    POOL.get_or_init(|| {
        let threads = std::env::var(THREADS_VAR)
            .ok()
            .and_then(|value| value.parse::<usize>().ok())
            .filter(|&threads| threads > 0)
            .unwrap_or_else(|| {
                std::thread::available_parallelism()
                    .map_or(1, |cores| cores.get().saturating_sub(1))
                    .max(1)
            });
        log::debug!("JPEG XL decode pool: {threads} threads");
        rayon::ThreadPoolBuilder::new()
            .num_threads(threads)
            .thread_name(|index| format!("jxl-{index}"))
            .build()
            .expect("building the JPEG XL thread pool")
    })
}

/// Runs jxl-rs's tasks on [`pool`]. jxl-rs only calls `run_ordered`, whose
/// default implementation starts `num_threads` workers through `run`.
pub struct RayonRunner;

impl JxlParallelRunner for RayonRunner {
    fn run(&mut self, num: usize, fun: &JxlParallelRunnerFun<'_>) -> jxl::error::Result<()> {
        pool().install(|| (0..num).into_par_iter().try_for_each(fun))
    }

    fn num_threads(&self) -> usize {
        pool().current_num_threads()
    }
}
