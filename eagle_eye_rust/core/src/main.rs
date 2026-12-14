/// Eagle Eye Core — Rust performance layer
/// Commands:
///   extract-frames  — seek-based frame extraction (skips unneeded frames)
///   diff-frames     — fast scene-change detection via parallel pixel diff
///   grab-stream     — concurrent multi-stream frame grabber (HTTP/RTSP via ffmpeg)

use clap::{Parser, Subcommand};
use image::{DynamicImage, GenericImageView, ImageReader};
use rayon::prelude::*;
use serde::Serialize;
use serde_json;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::Instant;
use std::fs;

// ── CLI ────────────────────────────────────────────────────────────────────────

#[derive(Parser)]
#[command(name = "eagle_eye_core", about = "Eagle Eye Vision — Rust performance core")]
struct Cli {
    #[command(subcommand)]
    command: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// Extract frames from a video at a fixed interval using ffmpeg seek (fast)
    ExtractFrames {
        /// Input video path or RTSP/HTTP URL
        #[arg(long)]
        input: String,
        /// Output directory for JPEG frames
        #[arg(long)]
        outdir: String,
        /// Sample interval in seconds (default 3.0)
        #[arg(long, default_value = "3.0")]
        interval: f64,
        /// Max duration to extract in seconds (0 = full video)
        #[arg(long, default_value = "0")]
        max_secs: u64,
    },
    /// Compare two frames and return mean absolute diff (scene change detection)
    DiffFrames {
        /// Path to frame A
        #[arg(long)]
        a: String,
        /// Path to frame B
        #[arg(long)]
        b: String,
        /// Scene-change threshold (default 35.0, prints "CHANGED" or "SAME")
        #[arg(long, default_value = "35.0")]
        threshold: f64,
    },
    /// Grab frames from multiple streams concurrently into one output directory
    GrabStream {
        /// Comma-separated list of stream URLs
        #[arg(long)]
        urls: String,
        /// Output directory (frames saved as cam{N}_{timestamp}.jpg)
        #[arg(long)]
        outdir: String,
        /// How many seconds between frame grabs per camera (default 3)
        #[arg(long, default_value = "3")]
        interval: u64,
        /// Total seconds to run (0 = run until Ctrl-C)
        #[arg(long, default_value = "0")]
        duration: u64,
    },
}

// ── Output types ───────────────────────────────────────────────────────────────

#[derive(Serialize)]
struct ExtractResult {
    frames: Vec<FrameEntry>,
    total: usize,
    elapsed_ms: u128,
}

#[derive(Serialize)]
struct FrameEntry {
    path: String,
    timestamp_s: f64,
}

#[derive(Serialize)]
struct DiffResult {
    mean_diff: f64,
    changed: bool,
    threshold: f64,
    elapsed_ms: u128,
}

// ── extract-frames ─────────────────────────────────────────────────────────────

fn extract_frames(input: &str, outdir: &str, interval: f64, max_secs: u64) {
    let t0 = Instant::now();
    fs::create_dir_all(outdir).expect("Cannot create output directory");

    // Get video duration via ffprobe
    let duration = get_video_duration(input).unwrap_or(0.0);
    let end = if max_secs > 0 { f64::min(max_secs as f64, duration) } else { duration };

    let mut timestamps: Vec<f64> = Vec::new();
    if end > 0.0 {
        let mut t = 0.0_f64;
        while t <= end {
            timestamps.push(t);
            t += interval;
        }
    } else {
        // Unknown duration (live stream) — extract up to 1 hour of samples
        let mut t = 0.0_f64;
        while t <= 3600.0 {
            timestamps.push(t);
            t += interval;
        }
    }

    // Extract each frame with ffmpeg seek — parallel using Rayon
    let frames: Vec<Option<FrameEntry>> = timestamps
        .par_iter()
        .map(|&ts| {
            let out_path = format!("{}/frame_{:08.3}.jpg", outdir, ts);
            let status = Command::new("ffmpeg")
                .args([
                    "-y",
                    "-ss", &format!("{:.3}", ts),
                    "-i", input,
                    "-vframes", "1",
                    "-q:v", "2",
                    &out_path,
                ])
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();

            match status {
                Ok(s) if s.success() && Path::new(&out_path).exists() => Some(FrameEntry {
                    path: out_path,
                    timestamp_s: ts,
                }),
                _ => None,
            }
        })
        .collect();

    let frames: Vec<FrameEntry> = frames.into_iter().flatten().collect();
    let result = ExtractResult {
        total: frames.len(),
        elapsed_ms: t0.elapsed().as_millis(),
        frames,
    };
    println!("{}", serde_json::to_string(&result).unwrap());
}

fn get_video_duration(path: &str) -> Option<f64> {
    let out = Command::new("ffprobe")
        .args([
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            path,
        ])
        .output()
        .ok()?;

    let text = String::from_utf8_lossy(&out.stdout);
    let v: serde_json::Value = serde_json::from_str(&text).ok()?;
    let dur = v["format"]["duration"].as_str()?;
    dur.parse::<f64>().ok()
}

// ── diff-frames ────────────────────────────────────────────────────────────────

fn diff_frames(a_path: &str, b_path: &str, threshold: f64) {
    let t0 = Instant::now();

    let img_a = load_gray(a_path).expect("Cannot load frame A");
    let img_b = load_gray(b_path).expect("Cannot load frame B");

    // Resize B to match A dimensions if needed
    let (w, h) = img_a.dimensions();
    let img_b = if img_b.dimensions() != (w, h) {
        img_b.resize_exact(w, h, image::imageops::FilterType::Nearest)
    } else {
        img_b
    };

    let pix_a = img_a.to_luma8();
    let pix_b = img_b.to_luma8();

    // Parallel mean absolute difference
    let sum: u64 = pix_a
        .as_raw()
        .par_iter()
        .zip(pix_b.as_raw().par_iter())
        .map(|(&a, &b)| (a as i32 - b as i32).unsigned_abs() as u64)
        .sum();

    let mean_diff = sum as f64 / (w * h) as f64;
    let changed = mean_diff > threshold;

    let result = DiffResult {
        mean_diff,
        changed,
        threshold,
        elapsed_ms: t0.elapsed().as_millis(),
    };
    println!("{}", serde_json::to_string(&result).unwrap());
}

fn load_gray(path: &str) -> Result<DynamicImage, Box<dyn std::error::Error>> {
    let img = ImageReader::open(path)?.decode()?;
    Ok(img)
}

// ── grab-stream ────────────────────────────────────────────────────────────────

fn grab_stream(urls_str: &str, outdir: &str, interval: u64, duration: u64) {
    let urls: Vec<&str> = urls_str.split(',').map(|s| s.trim()).collect();
    fs::create_dir_all(outdir).expect("Cannot create output directory");

    let deadline = if duration > 0 {
        Some(Instant::now() + std::time::Duration::from_secs(duration))
    } else {
        None
    };

    eprintln!("[grab-stream] Watching {} streams, interval={}s", urls.len(), interval);

    // Spawn one thread per camera using Rayon's thread pool
    let outdir_owned = outdir.to_string();
    let urls_owned: Vec<String> = urls.iter().map(|s| s.to_string()).collect();

    std::thread::scope(|scope| {
        for (cam_id, url) in urls_owned.iter().enumerate() {
            let url = url.clone();
            let outdir = outdir_owned.clone();
            let deadline = deadline;

            scope.spawn(move || {
                loop {
                    if let Some(d) = deadline {
                        if Instant::now() >= d { break; }
                    }

                    let ts = std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .map(|d| d.as_secs())
                        .unwrap_or(0);

                    let out_path = format!("{}/cam{}_{}.jpg", outdir, cam_id, ts);

                    Command::new("ffmpeg")
                        .args([
                            "-y",
                            "-rtsp_transport", "tcp",
                            "-i", &url,
                            "-vframes", "1",
                            "-q:v", "2",
                            &out_path,
                        ])
                        .stdout(Stdio::null())
                        .stderr(Stdio::null())
                        .status()
                        .ok();

                    if Path::new(&out_path).exists() {
                        eprintln!("[cam{}] {}", cam_id, out_path);
                    }

                    std::thread::sleep(std::time::Duration::from_secs(interval));
                }
            });
        }
    });
}

// ── entry point ────────────────────────────────────────────────────────────────

fn main() {
    let cli = Cli::parse();
    match cli.command {
        Cmd::ExtractFrames { input, outdir, interval, max_secs } => {
            extract_frames(&input, &outdir, interval, max_secs);
        }
        Cmd::DiffFrames { a, b, threshold } => {
            diff_frames(&a, &b, threshold);
        }
        Cmd::GrabStream { urls, outdir, interval, duration } => {
            grab_stream(&urls, &outdir, interval, duration);
        }
    }
}
