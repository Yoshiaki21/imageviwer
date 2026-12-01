//! JPEG XL decoding, through jxl-rs's own API.
//!
//! `image` has no JPEG XL variant of its own, so this cannot go through
//! `decode_as`. jxl-rs writes 8-bit BGRA itself, so there is no conversion or
//! channel swap afterwards. It also applies the header's orientation; only
//! the first frame of an animation is decoded.

use std::path::Path;

use anyhow::{bail, Context as _, Result};
use jxl::api::{
    Event, JxlColorType, JxlDataFormat, JxlDecoder as Decoder, JxlDecoderOptions, JxlOutputBuffer,
    JxlPixelFormat,
};

use super::jxl_runner::RayonRunner;
use super::{DecodedImage, ImageDecoder, ImageFormat};

pub struct JxlDecoder;

impl ImageDecoder for JxlDecoder {
    fn format(&self) -> ImageFormat {
        ImageFormat::Jxl
    }

    fn decode(&self, path: &Path) -> Result<DecodedImage> {
        // The whole file at once: the decoder then never waits on reads.
        let data = std::fs::read(path).context("reading file")?;
        decode_bytes(&data)
    }
}

fn decode_bytes(data: &[u8]) -> Result<DecodedImage> {
    let mut input = data;
    let mut decoder = Decoder::new(JxlDecoderOptions::default());
    if decoder
        .process(&mut input, None, None)
        .context("reading header")?
        != Event::BasicInfo
    {
        bail!("truncated JPEG XL file");
    }

    let info = decoder.basic_info().context("no basic info")?;
    let (width, height) = info.size;
    let extra_channels = info.extra_channels.len();
    // BGRA for every image: jxl-rs spreads grayscale to three channels and
    // fills alpha with 255 when the image has none (both covered by tests).
    let color_type = JxlColorType::Bgra;
    decoder
        .set_pixel_format(JxlPixelFormat {
            color_type,
            color_data_format: Some(JxlDataFormat::U8 { bit_depth: 8 }),
            // Alpha travels inside the colour output; nothing else is shown.
            extra_channel_format: vec![None; extra_channels],
        })
        .context("setting pixel format")?;

    let row_bytes = width * color_type.samples_per_pixel();
    let mut pixels = vec![0u8; row_bytes * height];
    {
        let mut output = JxlOutputBuffer::new(&mut pixels, height, row_bytes);
        loop {
            match decoder
                .process(
                    &mut input,
                    Some(std::slice::from_mut(&mut output)),
                    Some(&mut RayonRunner),
                )
                .context("decoding pixels")?
            {
                Event::FrameHeader => {}
                Event::FrameComplete { .. } => break,
                _ => bail!("truncated JPEG XL file"),
            }
        }
    }

    let width = u32::try_from(width).context("image too wide")?;
    let height = u32::try_from(height).context("image too tall")?;
    DecodedImage::from_bgra(width, height, pixels)
}
