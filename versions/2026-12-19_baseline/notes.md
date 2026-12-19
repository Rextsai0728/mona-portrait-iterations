# v7 BASELINE: live Mona Lisa in TouchDesigner (Dec 19, 17:30)

**Date:** 2026-12-19 · **Week:** W51 · **Status:** current base. Every future change starts from a copy of this.

## What changed from v6
- **Camera:** the TD Video Device In TOP only got the first frame from OBS Virtual Camera and then froze, so the portrait stopped moving. Now the AI engine reads the camera directly (OpenCV DirectShow), **finding the device by name** (`--cam obs`), not by index, because the index changes between days. If the picture is completely static for 8 s, or cannot be read, the engine reopens it or falls back to the next camera (OBS → physical webcam). So start order no longer matters, and a machine without OBS still works.
- Mirrored input by default (`LP_CAM_MIRROR=1`).
- **Gaze correction:** the laptop camera sits above the screen, so viewers always look "down" at her. The eye direction is corrected with a hot-reloadable JSON (`gaze_1219.json`). The author approved it.
- The mouth opens with **teeth** and she can smile (`mouth_closed_vs_open.jpg`).
- The author confirmed on real hardware that she follows his face, with no stretched neck and no bouncing frame.

## Architecture
See the diagram in the main README. In short: OBS Virtual Camera → `lp_engine.py` (FasterLivePortrait + MediaPipe, ~8 FPS on an RTX 3050 4 GB) → OSC values + Spout frames → TouchDesigner motion (CHOP) + compose (TOP) → 1280×800 projector output at 60 FPS.

## Next (already in testing after the base)
- `next_hairneck_01.jpg` / `next_hairneck_03.jpg`: keep the side hair on big turns, and use a neck pivot so the neck does not lengthen on tilts (default OFF, toggled with a JSON file).
- Voice interaction as a separate plug-in, a plug-in "hub" architecture, and a 6-hour stability test (the exhibition runs 6 hours a day for 2 weeks).

## Files
- `code/lp_engine.py`: the AI engine (camera, FasterLivePortrait, OSC/Spout, visitor log, watchdog).
- `code/lp_engine_rgbfix.py`: an import hook that fixes the upstream BGR → RGB bug before MediaPipe.
- `code/lp_nodes_build.py`: builds the TouchDesigner network (`LP_LEAN=1` for this base).
- The base `.toe` is the v3 toe (see the previous folder) rebuilt with the camera default `camobs`.

## Video
Coming soon. See `RECORDING_TODO.md` at the repo root.
