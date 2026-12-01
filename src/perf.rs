//! Timings for comparing builds, logged only with `--features perf-log`:
//! startup to the first image on screen, an image switch from the request to
//! the image on screen, and the frame time while zoomed or panning.
//!
//! Without the feature every probe is an empty function and nothing is
//! measured, so normal builds are unaffected.

#[cfg(feature = "perf-log")]
pub use enabled::*;

#[cfg(not(feature = "perf-log"))]
pub use disabled::*;

#[cfg(feature = "perf-log")]
mod enabled {
    use std::cell::RefCell;
    use std::rc::Rc;
    use std::sync::OnceLock;
    use std::time::{Duration, Instant};

    use gpui_kit::*;

    static PROCESS_START: OnceLock<Instant> = OnceLock::new();

    /// Call first thing in `main`; startup is measured from here.
    pub fn mark_process_start() {
        PROCESS_START.get_or_init(Instant::now);
    }

    /// Per-window measurements. Times end when the frame showing the result
    /// is painted.
    #[derive(Default)]
    pub struct Probe(Rc<RefCell<State>>);

    #[derive(Default)]
    struct State {
        first_image_logged: bool,
        switch_requested: Option<Instant>,
        image_changed: bool,
        zoom_frames: FrameStats,
    }

    #[derive(Default)]
    struct FrameStats {
        count: u32,
        total: Duration,
        max: Duration,
    }

    impl FrameStats {
        fn record(&mut self, frame: Duration) {
            self.count += 1;
            self.total += frame;
            self.max = self.max.max(frame);
        }

        fn flush(&mut self) {
            if self.count == 0 {
                return;
            }
            log::info!(
                "zoom/pan frames: {} frames, avg {:.2} ms, max {:.2} ms",
                self.count,
                ms(self.total / self.count),
                ms(self.max)
            );
            *self = Self::default();
        }
    }

    impl Probe {
        /// The user asked for another image (a key, click, wheel notch or R).
        pub fn switch_requested(&self) {
            self.0.borrow_mut().switch_requested = Some(Instant::now());
        }

        /// A different image was put on screen.
        pub fn image_changed(&self) {
            self.0.borrow_mut().image_changed = true;
        }

        /// Call at the start of `render`; the element it returns must be added
        /// to the frame so that its paint marks when the frame was painted.
        pub fn frame(&self, has_image: bool, zoomed: bool) -> Option<AnyElement> {
            let started = Instant::now();
            let mut state = self.0.borrow_mut();
            let first_image = has_image && !state.first_image_logged;
            state.first_image_logged |= has_image;
            let switch = if std::mem::take(&mut state.image_changed) {
                state.switch_requested.take()
            } else {
                None
            };
            if !zoomed {
                state.zoom_frames.flush();
            }
            drop(state);

            let shared = self.0.clone();
            let marker = canvas(
                |_, _, _| {},
                move |_, _, _, _| {
                    let painted = Instant::now();
                    if first_image {
                        if let Some(start) = PROCESS_START.get() {
                            log::info!(
                                "startup to first image painted: {:.1} ms",
                                ms(painted - *start)
                            );
                        }
                    }
                    if let Some(requested) = switch {
                        log::info!("image switch: {:.1} ms", ms(painted - requested));
                    }
                    if zoomed {
                        shared.borrow_mut().zoom_frames.record(painted - started);
                    }
                },
            )
            .absolute()
            .size_full();
            Some(marker.into_any_element())
        }
    }

    impl Drop for State {
        fn drop(&mut self) {
            self.zoom_frames.flush();
        }
    }

    fn ms(duration: Duration) -> f64 {
        duration.as_secs_f64() * 1000.
    }
}

#[cfg(not(feature = "perf-log"))]
mod disabled {
    use gpui_kit::AnyElement;

    pub fn mark_process_start() {}

    #[derive(Default)]
    pub struct Probe(());

    impl Probe {
        pub fn switch_requested(&self) {}

        pub fn image_changed(&self) {}

        pub fn frame(&self, _has_image: bool, _zoomed: bool) -> Option<AnyElement> {
            None
        }
    }
}
