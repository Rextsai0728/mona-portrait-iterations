# v0: Paper-puppet Mona Lisa (MediaPipe, no AI)

**Date:** 2026-11-29 · **Week:** W48 · **Status:** rejected as the base (it was the first working version)

## What it did
- The MediaPipe face landmarker (TouchDesigner palette) reads the viewer's face. It outputs head position, roll, blink and mouth-open values.
- A **2D paper-puppet warp** moves cut-out regions of the painting: she blinks when you blink, opens her mouth when you do, tilts with your head and scales as you lean in.
- It runs at 60 FPS, because there is no neural network.
- Camera fix the same day: OBS takes the USB webcam and TouchDesigner reads **OBS Virtual Camera**. Every later version keeps this rule.
- The same project also had a talk-to-her pipeline (faster-whisper → Gemini → TTS with lip-sync). It was dropped from the artwork.

## Why it was rejected
When the author re-tested it on Dec 19 the output was empty. The puppet style also looked like a paper cut-out, not a living painting.

## What I learned
- One camera owner (OBS) and many readers. Otherwise MediaPipe hangs, or the output stays black.
- Rule-based warping is fast but cannot invent pixels (teeth, the side of the face). That limit led to LivePortrait.

## Files
- `code/stage1_face.py`: TouchDesigner build script for the face → puppet stage.
- The `.toe` is not published because it embeds a third-party MCP plugin. Rebuild it with the script.
- No recording: this version needs a live MediaPipe camera, and showing the camera would mean showing the author's face. `source_portrait.jpg` is the public-domain input image.
