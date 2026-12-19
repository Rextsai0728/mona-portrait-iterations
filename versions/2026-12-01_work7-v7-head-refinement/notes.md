# v2: Work #7 v7 "head refinement" (the author's chosen "first success")

**Date:** 2026-12-01 · **Week:** W49 · **Status:** kept as a reference. The author named this the first version that felt right.

## What it did
- An overnight round of head-pose work:
  - estimate face length from eye–mouth distance;
  - a bridge with calibrate / recenter / profile commands;
  - fixed FLP reading a raised eyebrow as a head pitch;
  - background separation sped up from 100 ms to 7 ms.
- Quality pass against the official LivePortrait output: `official_vs_v7.mp4` shows official FLP on the left and ours after post-processing on the right.
- About 8 FPS from the AI bridge; TouchDesigner at 60 FPS.

## Why it matters
On Dec 19, after rejecting three later candidates, the author picked this file as "the first one that worked the way I meant". It follows your face without stretching the neck or bouncing the frame.

## Files
- `v7_output.mp4`, `official_vs_v7.mp4` (driver video cropped out), `td_contact_sheet.jpg`, `detail_zoom_montage.jpg`
- `code/INTERFACE_v7.md`: the bridge interface. The `.toe` is not published because it embeds a third-party plugin.
