# v1: "Avatar" scene, layered body + AI head (inside class Work #7)

**Date:** 2026-11-30 · **Week:** W49 · **Status:** intermediate

## What it did
- The Mona Lisa became one of three scenes in a hand-gesture class project (Work #7: pinch/frame to switch scenes).
- The painting was split into a **body layer** (`body_layer_no_head.jpg`) and a **background plate**, with an inpainted area behind the head. The AI-animated head was composited back on top through Spout.
- `baseline_ai_head.mp4` shows the AI head output on a public LivePortrait sample driving clip. The driver video is cropped out.

## Problems
- A dark seam at the neck.
- Head motion looked weaker than the official LivePortrait demo.

## What I learned
Separating head, body and background is necessary. But a hard cut at the neck always shows. The real fix (a soft neck gradient) only arrived on Dec 19.
