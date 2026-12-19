# v3: "LivePortrait Interactive Portrait v1" (standalone toe)

**Date:** 2026-12-01 · **Week:** W49 · **Status:** rejected (frame bounces / zooms)

## What it did
- Split out of the class project into its own `.toe`: auto-enable on start, a status line, a frozen-camera warning, Esc/F/R keys. TD 58 FPS / AI 8.1 FPS.
- The same day, 12 parameter sweeps (decoupling, mouth gamma, One-Euro filter, expression gain…) were run on recorded test clips. `param_sweep_grid.jpg` shows them, and `engine_v10_rec.mp4` is one engine output (driver cropped).
- Many tasks were outsourced (Gemini / Claude web rounds). The local machine was the only one with a GPU, so every result was verified here.

## Why it was rejected
The framing zoomed in and out and the frame "bounced" as the viewer moved. The author's rule from then on: **the frame never bounces or zooms.**

## Files
`1_loading.jpg`, `2_ai_running.jpg`, `param_sweep_grid.jpg`, `engine_v10_rec.mp4`, `code/LivePortrait_v1.toe` (12 KB), `code/lp_standalone_build.py`
