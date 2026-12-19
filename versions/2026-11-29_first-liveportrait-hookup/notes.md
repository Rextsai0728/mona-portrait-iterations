# v0.5: First LivePortrait hook-up (FasterLivePortrait, screen-grabbed)

**Date:** 2026-11-29 · **Week:** W48 · **Status:** superseded the same week

## What it did
- Installed **FasterLivePortrait** (TensorRT build, 9 engines) on an RTX 3050 Laptop with 4 GB VRAM.
- Added an "AI" option next to the paper puppet. The FLP preview window is captured with a Screen Grab TOP and switched into the output.

## Why it was superseded
- A screen grab is fragile: it depends on window focus, and resolution and latency are uncontrolled.
- FLP's demo `run.py` always opens camera 0, so wrapper scripts were needed.

## What I learned
The AI process must be a **separate engine** that talks to TouchDesigner over a defined interface. On Dec 2 this became OSC plus Spout.

## Files
`code/stage1_flp_option.py`. No media was saved from this step.
