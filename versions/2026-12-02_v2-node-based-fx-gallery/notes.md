# v4: v2 "node version", where Python only does AI and everything else is TouchDesigner nodes

**Date:** 2026-12-02 → 12-04 · **Week:** W49 · **Status:** main line for two weeks, rejected on Dec 19 (head stretch)

## What it did
- A new architecture. `lp_engine.py` runs FasterLivePortrait plus MediaPipe. It sends raw face values to TD over OSC 7020, receives control on OSC 7021, and sends frames as Spout RGBA. Motion smoothing is a CHOP network and compositing a TOP network, so the logic is visible in TD, not hidden in a Python black box.
- **23 framing effects** (frame, sfumato, halftone, god rays…), switched with the M key. A **gallery** cycles through portraits with N/P, and there is an idle animation.
- Tested on 56 public-domain portraits. Found and fixed an upstream FLP bug where BGR frames were fed to MediaPipe (red/blue swapped). It affected 14 of 34 portraits.
- Blink fix: false blinks when looking down went from 0.56 to 0. Status warnings only on the laptop, never on the projector.
- 2-hour soak test: 0 errors, 8.5 AI FPS, stable VRAM. With everything on, VRAM was 3,645 MiB, over the 3.6 GB budget.

## Why it was rejected
On large movements the 2D warping **stretched the head out of the body** (the "giraffe neck"). The effects and the gallery were also more than the piece needed.

## What I learned
- The engine ↔ TD interface (OSC + Spout + a UDP command/status port) was worth it. The final base still uses it.
- Effects cost VRAM even when switched off (popout ~260 MiB, fx_switcher ~220 MiB).

## Files
`fx_overview_23.jpg`, `fx_slideshow.mp4`, `fx_sheet_A.jpg`, `gallery_frame.jpg`, `td_recording_2s.mp4` (TD output), `code/` (interface spec, motion/compose build scripts, the Dec 4 toe)
