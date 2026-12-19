# Recording TODO

This round used only existing screenshots and test outputs. No TouchDesigner session was opened to record, to save GPU time and usage. These are the clips to add later.

**Target format:** about 10 s, H.264 `.mp4` (plus an optional `thumb.gif`), width ≤ 960 px (GIF ≤ 320 px), each file < 10 MB. Record **only the Mona Lisa output**: never the live camera or a real face. Drive the AI with the recorded test clip `C:\td_envs\flp_tmp\test_me_rt.mp4` (engine `Camsource = video`). Do not use a real camera.

**Before opening TD on the shared machine:**
- run `tasklist | findstr TouchDesigner` and `nvidia-smi`;
- wait if another TD is running or more than 2.8 GB of VRAM is in use;
- `project7_switch\v8_nodes\test\tdrun.py` already queues behind other TD instances and respects the `PAUSE` file;
- only kill the PID you started.

**Helper:** a variant of `project7_switch\v8_nodes\test\t_lean.py` that saves `/project1/OUT` every 80–100 ms for 10 s (`T_N=120 T_MS=80`). Turn the frames into a clip with `ffmpeg -framerate 12 -i f%02d.jpg -vf scale=480:-2 -c:v libx264 -crf 26 -pix_fmt yuv420p out.mp4`.

| Priority | Version folder | What to record | Source `.toe` / script | Notes |
|---|---|---|---|---|
| 1 | `2026-12-19_baseline` | 10 s of the base following the test clip: yaw ±45°, tilt, mouth with teeth | `Desktop\Touch Designer\蒙娜麗莎_基底版\蒙娜麗莎_LivePortrait_基底版.toe` (being rebuilt by a teammate on Dec 19; otherwise rebuild the v3 toe with `LP_LEAN=1`) | Real-time capture. The existing 1-fps strip is in `2026-12-19_v3-standalone-neck-fix` |
| 2 | `2026-12-19_baseline` | hair/neck fix OFF vs ON, side by side | same, toggling `Desktop\Touch Designer\蒙娜麗莎_基底版\頭髮脖子測試\開啟測試.bat` / `關閉測試.bat` | Stills exist (`next_hairneck_*.jpg`) |
| 3 | `2026-12-19_v3-standalone-neck-fix` | real-time 10 s (now only 1 fps) | `Desktop\Touch Designer\蒙娜麗莎_新底版_1219\蒙娜麗莎_LivePortrait_獨立版_v3.toe` | `T_WINDOW=1 python tdrun.py t_lean.py <out> 420` |
| 4 | `2026-12-17_v2-state-machine-rejected` | the "giraffe neck" in motion: a big head turn | `Desktop\Touch Designer\LivePortrait互動肖像\LivePortrait互動肖像_v2_節點版.toe` | Shows *why* it was rejected; only stills exist now |
| 5 | `2026-12-01_lp-v1-standalone` | frame bounce / zoom as the viewer moves | `Desktop\Touch Designer\LivePortrait互動肖像\LivePortrait互動肖像_v1.toe` (read-only) | Needs the old FLP bridge (`td_digital_human\tools\flp_bridge.py`) |
| 6 | `2026-12-01_work7-v7-head-refinement` | TD output of the author's "first success" | `Desktop\Touch Designer\蒙娜麗莎_新底版_1219\蒙娜麗莎_底版_來自作品七v7頭部精修.toe` (enable `/project1/flp_portrait`, switch to the avatar scene) | Offline AI clips already exist |
| 7 | `2026-11-29_paper-puppet-mediapipe` | the paper puppet reacting | `Desktop\Touch Designer\td_digital_human\dh_full_v3_obs.toe` | MediaPipe palette reads a camera. Feed OBS Virtual Camera with a media source playing the test clip, and record only `portrait_out` |
| 8 | `2026-12-03_popout-2d-head-rejected` | the 2D head leaning out, in motion | v2 node toe from Dec 3 (`project7_switch\v8_nodes\returned\before_v11a2_1204\`) + `popout_build.py` | Optional |

Not recordable or not needed: the prelude (live camera only), the first LivePortrait hook-up (screen-grab era), the web version (live at https://rextsai0728.github.io/mona-frame/).
