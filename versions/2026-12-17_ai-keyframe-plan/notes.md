# Route: AI-video keyframe chaining (K0…K8)

**Date:** 2026-12-17 · **Week:** W51 · **Status:** paused

## Plan
Generate keyframes K1–K8 (lean out, grab the frame, empty painting…) with an image model. Chain them with first/last-frame video generation. Assemble an idle loop (330 frames) and an unstable sequence (450 frames) with masks and depth for TD's digital rain.

## What was built
- `K0_frame_composition.jpg`: the master composition (painting rectangle x735 y290 w450 h670).
- `code/check_keyframes.py`: an automatic gate for generated frames. Wall RMSE < 6, frame RMSE < 10, the face must be wide enough, and the "empty" frames must stay inside the frame.

## Why it was paused
It was reviewed on Dec 19 together with the web version. The author wanted the **live, face-following TouchDesigner piece**, not pre-made footage.
