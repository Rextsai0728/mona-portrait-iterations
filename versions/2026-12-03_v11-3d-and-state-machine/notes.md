# Route: v11 real 3D body (TripoSR + rig), empty-painting inpaint, full state machine

**Date:** 2026-12-03 → 12-04 · **Week:** W49 · **Status:** state machine kept as an idea; 3D quality not good enough

## What it did
1. A public-domain high-resolution Mona Lisa (C2RMF scan, 7479×11146).
2. **LaMa inpainting** of an "empty painting" (sitter removed) for the moment she leaves the frame: `lama_inpaint_compare.jpg`.
3. **TripoSR** image-to-3D, re-run on an A-pose reference so the arms are separate: `triposr_turntable.mp4`, `triposr_apose_4view.jpg`.
4. Auto-rig in Blender with 21 Mixamo-style bones: `rig_test.mp4`.
5. A **TD state machine** LIVE → OMEN → UNSTABLE (digital rain) → EMPTY_WAIT → slow restore when someone returns: `state_machine_sheet.jpg`. TD 60 FPS, VRAM 3.1–3.3 GB, GPU temperature 67→77 °C in 45 s.

## Why it was not kept
TripoSR gave a relief-like, blurry face. The state machine was later merged (Dec 17), but it sat on top of the 2D head that the author rejected.

## Files
`code/mona_v11_a2_build.py` (state machine), `code/popout_render.py` (Blender render script)
