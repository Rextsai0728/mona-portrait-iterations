# v5: v2 node version + state machine with "median dwell time" (rejected: giraffe neck)

**Date:** 2026-12-17 · **Week:** W51 · **Status:** rejected on Dec 19

## What it did
- The v11 state machine merged into the main toe: LIVE → OMEN (3 s before) → UNSTABLE (digital rain eats the painting) → EMPTY_WAIT.
- **When she loses control is set by data.** The engine's anonymous visitor log records how long each person stays. UNSTABLE starts at the *median* dwell time (clamped 12–30 s, reloaded every 5 minutes). This came directly from the author's interview answer.
- Automated test: all states correct, TD 60 FPS. But VRAM was 3.8–3.9 GB with background apps open (over budget).

## Why it was rejected
The author: **"Never 2D stretching (giraffe neck). I want 3D; head turns should reach ±45–60°."** The frames above look fine as stills, but in motion the live head was stretched out of the body.

## What I learned
Write down the hard rules (no 2D stretch, no frame bounce, camera through OBS) and check every candidate against them *before* building on it.
