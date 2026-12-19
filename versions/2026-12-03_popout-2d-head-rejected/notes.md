# Rejected route: 2D "pop-out", where her head leans out of the frame when nobody is there

**Date:** 2026-12-03 · **Week:** W49 · **Status:** rejected

## Idea
From the author's interview: when nobody is watching, she is **lonely**. She looks around, and her head leans out of the frame. When someone comes, the interaction starts.

## What was built
A TouchDesigner module (`code/popout_build.py`): mask the head, move it above the frame edge, add a shadow and a scripted 50-second attract loop. GPU cost about 2 ms.

## Why it was rejected
Moving a flat 2D head cut-out reads as a **stretched neck / sticker**, not a 3D person. The author wants a head that turns in real 3D (±45–60°) and never a 2D stretch.

## What I learned
"Breaking the frame" needs real depth (3D or pre-rendered footage), not 2D warping. This sent the project to Blender and 3D for two weeks.
