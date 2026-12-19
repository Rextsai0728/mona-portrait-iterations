# Route: v9 pre-rendered Blender clips, "lonely" idle and "unstable" break-out

**Date:** 2026-12-03 · **Week:** W49 · **Status:** kept as a backup, not used in the base

## What it did
- Blender (5.3) renders 1280×800 clips: the painting sits in a frame on a wall, and in the idle clip the figure moves *in* the frame. TD plays them when nobody is present (state machine: interactive → lonely → woken).
- This follows the performance budget: heavy effects are pre-rendered in Blender, and TD only plays them and adds the interaction.

## Why it was not kept
It still relied on stretching the 2D painting (see `B_lonely_1s.jpg`), and the TD switch between live AI and clip was visible.

## Files
`lonely_idle.mp4`, `unstable.mp4`, `A_interactive.jpg`, `B_lonely_1s.jpg`, `E_unstable.jpg`
