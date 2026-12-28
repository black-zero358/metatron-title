//! QuickTime Animation, straight 8-bit ARGB. Only the previous picture and
//! the sample index stay in memory. The caller owns each compressed packet.

const FPS: u32 = 60;
const HEADER_LEN: u64 = 36;
const MATRIX: [u32; 9] = [1 << 16, 0, 0, 0, 1 << 16, 0, 0, 0, 1 << 30];

pub struct Movie {
    width: usize,
    height: usize,
    previous: Vec<u8>,
    sizes: Vec<u32>,
    sync: Vec<u32>, // QuickTime numbers samples from 1.
}

impl Movie {
    pub fn new(width: usize, height: usize) -> Self {
        assert!((1..=65535).contains(&width) && (1..=65535).contains(&height));
        let bytes = (width * height).checked_mul(4).expect("frame too large");
        Self {
            width,
            height,
            previous: vec![0; bytes],
            sizes: Vec::new(),
            sync: Vec::new(),
        }
    }

    /// Encode a complete, tightly packed, non-premultiplied RGBA picture.
    pub fn frame(&mut self, rgba: &[u8]) -> Vec<u8> {
        assert_eq!(rgba.len(), self.previous.len());
        let stride = self.width * 4;
        let rows = || {
            rgba.chunks_exact(stride)
                .zip(self.previous.chunks_exact(stride))
        };
        let (first, end) = if self.sizes.is_empty() {
            (0, self.height)
        } else {
            let Some(first) = rows().position(|(a, b)| a != b) else {
                // A no-op sample still consumes exactly one tick.
                self.sizes.push(7);
                return vec![0, 0, 0, 7, 0, 0, 0];
            };
            (first, rows().rposition(|(a, b)| a != b).unwrap() + 1)
        };

        // Refresh on the first change after a second. Static holds stay tiny.
        let number = self.sizes.len() as u32 + 1;
        let key = self.sync.last().is_none_or(|last| number - last >= FPS);
        let mut packet = Vec::with_capacity(self.sizes.last().copied().unwrap_or(4096) as usize);
        packet.extend([0; 4]); // packet size, filled in below
        let (first, end) = if key {
            self.sync.push(number);
            packet.extend([0, 0]);
            (0, self.height)
        } else {
            // Flag 8 supplies a vertical subrange. The other two words are reserved.
            for word in [8, first as u16, 0, (end - first) as u16, 0] {
                packet.extend(word.to_be_bytes());
            }
            (first, end)
        };
        for y in first..end {
            let range = y * stride..(y + 1) * stride;
            let line = &rgba[range.clone()];
            let old = &mut self.previous[range];
            if !key && line == old {
                packet.extend([1, 255]); // unchanged line
            } else {
                encode_line(&mut packet, line, if key { &[] } else { old });
                old.copy_from_slice(line);
            }
        }
        packet.push(0); // end of picture
        let size = u32::try_from(packet.len()).unwrap();
        packet[..4].copy_from_slice(&size.to_be_bytes());
        self.sizes.push(size);
        packet
    }

    /// Prefix the packets with this fixed-size header, generated after the last frame.
    pub fn header(&self) -> Vec<u8> {
        let mdat_len = 16 + self.sizes.iter().map(|&size| u64::from(size)).sum::<u64>();
        let mut out = Vec::with_capacity(HEADER_LEN as usize);
        out.extend(b"\0\0\0\x14ftypqt  \0\0\0\0qt  ");
        out.extend(b"\0\0\0\x01mdat"); // extended atom size, also on 32-bit WASM
        out.extend(mdat_len.to_be_bytes());
        out
    }

    /// Append the movie index after the packets. One media tick is one frame.
    pub fn finish(&self) -> Vec<u8> {
        let n = self.sizes.len() as u32;
        let time = [0, 0, 0, FPS, n];
        let mut out = Writer(Vec::new());
        out.atom(b"moov", |w| {
            w.atom(b"mvhd", |w| {
                w.words(&time);
                w.words(&[1 << 16, 1 << 24, 0, 0]); // normal rate and volume
                w.words(&MATRIX);
                w.words(&[0, 0, 0, 0, 0, 0, 2]);
            });
            w.atom(b"trak", |w| {
                w.atom(b"tkhd", |w| {
                    w.words(&[7, 0, 0, 1, 0, n, 0, 0, 0, 0]);
                    w.words(&MATRIX);
                    w.words(&[(self.width as u32) << 16, (self.height as u32) << 16]);
                });
                w.atom(b"mdia", |w| {
                    w.atom(b"mdhd", |w| {
                        w.words(&time);
                        w.words(&[0]);
                    });
                    w.handler(b"mhlrvide", b"VideoHandler");
                    w.atom(b"minf", |w| {
                        w.atom(b"vmhd", |w| w.words(&[1, 0, 0]));
                        w.handler(b"dhlrurl ", b"DataHandler");
                        w.atom(b"dinf", |w| {
                            w.atom(b"dref", |w| {
                                w.words(&[0, 1]);
                                w.atom(b"url ", |w| w.words(&[1]));
                            });
                        });
                        w.atom(b"stbl", |w| self.sample_table(w));
                    });
                });
            });
        });
        out.0
    }

    fn sample_table(&self, out: &mut Writer) {
        out.atom(b"stsd", |w| {
            w.words(&[0, 1]);
            w.atom(b"rle ", |w| {
                w.words(&[0, 1, 0, 0, 0, 0]);
                w.0.extend((self.width as u16).to_be_bytes());
                w.0.extend((self.height as u16).to_be_bytes());
                w.words(&[72 << 16, 72 << 16, 0]); // horizontal and vertical resolution
                w.0.extend(b"\0\x01\x09Animation"); // one frame, Pascal string
                w.0.extend([0; 22]);
                w.0.extend([0, 32, 255, 255]); // 32-bit ARGB, no palette
                w.atom(b"fiel", |w| w.0.extend([1, 0])); // progressive
            });
        });
        let n = self.sizes.len() as u32;
        out.atom(b"stts", |w| w.words(&[0, 1, n, 1]));
        out.atom(b"stss", |w| {
            w.words(&[0, self.sync.len() as u32]);
            w.words(&self.sync);
        });
        out.atom(b"stsc", |w| w.words(&[0, 1, 1, 1, 1])); // one sample per chunk
        out.atom(b"stsz", |w| {
            w.words(&[0, 0, n]);
            w.words(&self.sizes);
        });
        out.atom(b"co64", |w| {
            w.words(&[0, n]);
            let mut offset = HEADER_LEN;
            for &size in &self.sizes {
                w.0.extend(offset.to_be_bytes());
                offset += u64::from(size);
            }
        });
    }
}

// Every line starts with a skip count biased by one. Additional skips have
// opcode 0, so a single unchanged span may be arbitrarily wide.
fn skip(out: &mut Vec<u8>, mut n: usize) {
    while n > 254 {
        out.extend([255, 0]);
        n -= 254;
    }
    out.push(n as u8 + 1);
}

fn encode_line(out: &mut Vec<u8>, rgba: &[u8], previous: &[u8]) {
    let pixels = rgba.as_chunks::<4>().0;
    let old = previous.as_chunks::<4>().0;
    let same = |i: usize| old.get(i) == Some(&pixels[i]);
    let run = |i: usize| pixels.get(i + 1) == Some(&pixels[i]);
    let mut x = 0;
    while x < pixels.len() && same(x) {
        x += 1;
    }
    skip(out, x);
    while x < pixels.len() {
        let start = x;
        x += 1;
        if same(start) {
            while x < pixels.len() && same(x) {
                x += 1;
            }
            if x < pixels.len() {
                out.push(0);
                skip(out, x - start);
            }
        } else if run(start) {
            // Negative opcodes repeat one ARGB value 2..128 times.
            let end = pixels.len().min(start + 128);
            while x < end && pixels[x] == pixels[start] {
                x += 1;
            }
            out.push((256 - (x - start)) as u8);
            let [r, g, b, a] = pixels[start];
            out.extend([a, r, g, b]);
        } else {
            // Positive opcodes introduce 1..127 literal pixels.
            let end = pixels.len().min(start + 127);
            while x < end && !same(x) && !run(x) {
                x += 1;
            }
            out.push((x - start) as u8);
            for &[r, g, b, a] in &pixels[start..x] {
                out.extend([a, r, g, b]);
            }
        }
    }
    out.push(255); // -1 ends the line, preserving any unchanged tail
}

struct Writer(Vec<u8>);

impl Writer {
    fn atom(&mut self, name: &[u8; 4], write: impl FnOnce(&mut Self)) {
        let start = self.0.len();
        self.0.extend([0; 4]);
        self.0.extend(name);
        write(self);
        let size = u32::try_from(self.0.len() - start).unwrap();
        self.0[start..start + 4].copy_from_slice(&size.to_be_bytes());
    }

    fn words(&mut self, values: &[u32]) {
        for value in values {
            self.0.extend(value.to_be_bytes());
        }
    }

    fn handler(&mut self, kind: &[u8; 8], name: &[u8]) {
        self.atom(b"hdlr", |w| {
            w.words(&[0]);
            w.0.extend(kind);
            w.words(&[0, 0, 0]);
            w.0.push(name.len() as u8);
            w.0.extend(name);
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn packets_and_sync_samples() {
        let mut movie = Movie::new(1024, 8);
        let mut image = vec![0; 1024 * 8 * 4];
        let key = movie.frame(&image);
        assert_eq!(&key[4..12], &[0, 0, 1, 128, 0, 0, 0, 0]);
        let end = image.len();
        image[end - 4..].copy_from_slice(&[127, 0, 22, 1]);
        let delta = movie.frame(&image);
        assert_eq!(&delta[4..14], &[0, 8, 0, 7, 0, 0, 0, 1, 0, 0]);
        assert_eq!(
            &delta[14..],
            &[255, 0, 255, 0, 255, 0, 255, 0, 8, 1, 1, 127, 0, 22, 255, 0]
        );
        for _ in 0..360 {
            assert_eq!(movie.frame(&image), [0, 0, 0, 7, 0, 0, 0]);
        }
        image.fill(0);
        assert_eq!(movie.frame(&image), key);
        assert_eq!(movie.sync, [1, 363]);
    }

    #[test]
    fn large_movie_offsets() {
        let mut movie = Movie::new(3840, 2160);
        movie.sizes = vec![32 << 20; 312];
        movie.sync = vec![1, 61, 121, 181, 241, 301];
        let header = movie.header();
        assert_eq!(header.len() as u64, HEADER_LEN);
        assert_eq!(&header[28..], &(16 + 312 * (32u64 << 20)).to_be_bytes());
        let index = movie.finish();
        let table = index.windows(4).position(|x| x == b"co64").unwrap() + 12;
        for i in [0, 1, 128, 311] {
            let pos = table + 8 * i;
            let expected = HEADER_LEN + (i as u64) * (32u64 << 20);
            assert_eq!(&index[pos..pos + 8], &expected.to_be_bytes());
        }
    }

    // Includes hidden RGB at alpha 0, literal/run boundaries, long skips, sparse
    // updates spanning unchanged rows, clearing, a static hold, then a scene cut.
    fn update(frame: usize, image: &mut [u8], width: usize) {
        let pixels = image.as_chunks_mut::<4>().0;
        let last = pixels.len() - 1;
        match frame {
            0 => {
                pixels[0] = [2, 103, 240, 0];
                pixels[last] = [250, 13, 4, 1];
                for (x, p) in pixels[width..2 * width].iter_mut().enumerate() {
                    *p = [x as u8, (x >> 8) as u8, 99, (x % 256) as u8];
                }
            }
            1 => {
                for x in [0, 1, 127, 128, 254, 255, 509, 1023, width - 1, last] {
                    pixels[x] = [239, 201, 77, 128];
                }
            }
            2 => {
                pixels[width + 256..width + 385].fill([31, 11, 42, 254]);
                pixels[last] = [51, 79, 4, 255];
            }
            3 => pixels.fill([0; 4]),
            4 | 364 => {
                for (i, p) in pixels.iter_mut().enumerate() {
                    *p = (i as u32).wrapping_mul(0x7f13c5bd).to_le_bytes();
                }
            }
            365 => pixels[last] = [76, 18, 13, 2],
            _ => (),
        }
    }

    #[test]
    #[ignore = "requires ffmpeg and ffprobe; run with cargo test --release mov:: -- --ignored"]
    fn ffmpeg_round_trip() {
        use std::io::{Read, Seek, Write};
        use std::process::{Command, Stdio};

        let dir = std::path::Path::new(option_env!("CARGO_MANIFEST_DIR").unwrap_or("rust"))
            .join("../.work");
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join(format!("qtrle-test-{}.mov", std::process::id()));
        for (width, height, count) in [(1025, 9, 366), (1920, 1080, 6), (3840, 2160, 6)] {
            let mut image = vec![0; width * height * 4];
            {
                let mut movie = Movie::new(width, height);
                let mut file = std::fs::File::create(&path).unwrap();
                file.write_all(&movie.header()).unwrap();
                for i in 0..count {
                    update(i, &mut image, width);
                    file.write_all(&movie.frame(&image)).unwrap();
                }
                file.write_all(&movie.finish()).unwrap();
                file.rewind().unwrap();
                file.write_all(&movie.header()).unwrap();
            }

            let probe = Command::new("ffprobe")
                .args(["-v", "error", "-show_streams"])
                .arg(&path)
                .output()
                .unwrap();
            assert!(probe.status.success());
            let stream = String::from_utf8(probe.stdout).unwrap();
            for field in [
                "codec_name=qtrle",
                "pix_fmt=argb",
                "avg_frame_rate=60/1",
                "time_base=1/60",
                "start_pts=0",
                &format!("duration_ts={count}"),
                &format!("nb_frames={count}"),
            ] {
                assert!(
                    stream.lines().any(|line| line == field),
                    "{field} missing: {stream}"
                );
            }

            let mut decoder = Command::new("ffmpeg")
                .args(["-v", "error", "-xerror", "-i"])
                .arg(&path)
                .args(["-pix_fmt", "rgba", "-f", "rawvideo", "-"])
                .stdout(Stdio::piped())
                .spawn()
                .unwrap();
            let mut decoded = vec![0; image.len()];
            let stdout = decoder.stdout.as_mut().unwrap();
            image.fill(0);
            for i in 0..count {
                update(i, &mut image, width);
                stdout.read_exact(&mut decoded).unwrap();
                assert!(
                    image == decoded,
                    "RGBA mismatch at {width}x{height}, frame {i}"
                );
            }
            assert_eq!(stdout.read(&mut [0]).unwrap(), 0);
            assert!(decoder.wait().unwrap().success());
            std::fs::remove_file(&path).unwrap();
        }
    }
}
