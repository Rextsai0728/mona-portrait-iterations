# v6: Standalone Mona Lisa v3, the neck fix

**Date:** 2026-12-19 · **Week:** W51 · **Status:** kept → became the base

## The real cause of the "stretched head"
It was not the AI. In our background-separation step (`code/flp_bgsep.py`) the transition from the animated head to the static painting was only **0.18 × face height (≈16 px), a hard line**, and the clean background was cut straight across at the neck. When the head moved, the body stayed put and that line read as a stretched neck.

## Fix
- A smoothstep gradient from chin + 0.15·face height to chin + 1.10·face height (tunable with `LP_NECK_TOP` / `LP_NECK_BOT`).
- The clean-background hole only goes down to the chin, with a feathered edge (`mask_before_after.jpg`).
- A lean build (`LP_LEAN=1`) with no gallery, effects, popout or state machine. The output is just the portrait at 1280×800.

## Test (real AI engine, recorded test clip as the camera)
TD 59.9 FPS, AI 5–9 FPS, yaw ±45°, roll ±38°, mouth follows, neck line gone (`six_poses.jpg`; `engine_test_24s.mp4` is one frame per second).
Remaining: side hair clipped on big turns (`hair_turn_compare.jpg`), neck slightly long at 38° tilt.
