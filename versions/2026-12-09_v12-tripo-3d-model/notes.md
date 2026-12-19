# Route: v12 Tripo 3D model, cleaned up and projected with the painting

**Date:** 2026-12-09 → 12-17 · **Week:** W50–W51 · **Status:** backup (quality)

## What it did
- Tripo (commercial image-to-3D) gave a much better upper body than TripoSR.
- Cleanup in Blender (`code/s1b_fix_back_janus.py`): weld the split UV seams (69k → 43k vertices), fix the "Janus" back of the head, squash the waist. Result: `tripo_fixed_4view.jpg`.
- Projected the painting onto the model and checked a 45° head turn: `projected_turn45.jpg`. Pre-rendered idle slice: `blender_idle_slice.mp4`.

## Why it is only a backup
With one front-facing painting there is nothing to texture the side of the head, so it shows stretched stripes and a blurry face. Multi-view projection was planned on Dec 17, then put on hold.

## What I learned
A 3D turn needs side-view information. Either generate side views or let a neural renderer invent them (LivePortrait does this for moderate angles).
