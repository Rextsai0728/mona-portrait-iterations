# Mona Portrait: Iterations of an AI-driven interactive Mona Lisa (TouchDesigner + LivePortrait)

**Gallery view (GIFs and clips):** https://rextsai0728.github.io/mona-portrait-iterations/

> You stand in front of a projected Mona Lisa. She turns her head, blinks, opens her mouth and smiles **with your face**, live, at 60 FPS.
> When nobody is there, she is lonely. If you stay too long, she starts to lose control.

This repository documents how the piece got from a crude paper puppet (Nov 29, 2026) to the current baseline (Dec 19, 2026). It covers **17 steps in about 4 weeks**, including the routes that were rejected and why. The piece is part of the student exhibition **《框界視域》 *Framed Perception*** (Tunghai University, Taiwan) by **Tsai Tsung-Ho (蔡宗和)**, a first-year Applied Mathematics student.

Each step has its own folder in `versions/YYYY-MM-DD_name/` with media, a `notes.md` (what / why / what I learned) and, where small enough, the code or `.toe`.

## Timeline

| Week | Date | Version | Preview | What was done | Kept / rejected and why |
|---|---|---|---|---|---|
| W45–W47 | Nov 6–23 | [Prelude: camera portraits (p5.js → TouchDesigner)](versions/2026-11-06_prelude-matrix-text-portrait/notes.md) | *(no media)* | Camera-driven portrait sketches (digital-rain body, FaceMesh ripples) ported to TouchDesigner. This is the start of the exhibition. | **context**: Not the Mona Lisa yet. It introduced "face drives image" and the digital-rain look. |
| W48 | Nov 29 | [v0 Paper-puppet Mona (MediaPipe, no AI)](versions/2026-11-29_paper-puppet-mediapipe/notes.md) | <img src="versions/2026-11-29_paper-puppet-mediapipe/source_portrait.jpg" width="160"> | MediaPipe face values drive a 2D cut-out warp: blink, mouth, tilt, lean. 60 FPS. The camera goes through OBS Virtual Camera from day one. | **rejected**: Looked like a cut-out, and it cannot invent pixels (teeth, the side of the face). On the Dec 19 re-test it showed nothing. |
| W48 | Nov 29 | [v0.5 First LivePortrait hook-up](versions/2026-11-29_first-liveportrait-hookup/notes.md) | *(no media)* | Installed FasterLivePortrait (TensorRT) on a 4 GB RTX 3050 and screen-grabbed its window into TouchDesigner as an "AI" option. | **superseded**: A screen grab is fragile. It showed the AI must be a separate engine with a real interface (built Dec 2 as OSC + Spout). |
| W49 | Nov 30 | [v1 Layered body + AI head (class Work #7)](versions/2026-11-30_work7-avatar-layered-head/notes.md) | <img src="versions/2026-11-30_work7-avatar-layered-head/thumb.gif" width="160"> | The painting is split into a body layer, a background plate and an AI-animated head composited over Spout. It is one scene of a gesture-switching class project. | **intermediate**: A dark seam at the neck, and weaker motion than the official demo. |
| W49 | Dec 1 | [v2 Head refinement, the author's "first success"](versions/2026-12-01_work7-v7-head-refinement/notes.md) | <img src="versions/2026-12-01_work7-v7-head-refinement/thumb.gif" width="160"> | Head-pose fixes (eyebrow read as pitch, face-length estimate, recenter/calibrate), background separation 100 → 7 ms, post-processing checked against official FLP. AI about 8 FPS / TD 60. | **kept (reference)**: On Dec 19 the author picked this as the first version that behaved the way he meant. The final base returns to this feel. |
| W49 | Dec 1 | [v3 LivePortrait Interactive Portrait v1 (standalone)](versions/2026-12-01_lp-v1-standalone/notes.md) | <img src="versions/2026-12-01_lp-v1-standalone/thumb.gif" width="160"> | Its own toe: auto-start, status text, frozen-camera warning. 12 parameter sweeps (filters, mouth gamma, expression gain) on recorded clips. | **rejected**: The frame zoomed and bounced with the viewer. New rule: the frame never moves. |
| W49 | Dec 2–4 | [v4 Node version: AI engine + TD nodes, 23 effects, gallery](versions/2026-12-02_v2-node-based-fx-gallery/notes.md) | <img src="versions/2026-12-02_v2-node-based-fx-gallery/thumb.gif" width="160"> | New architecture: the Python engine does only AI and sends OSC + Spout; motion in CHOPs, compositing in TOPs. 23 framing effects, portrait gallery, blink fix, red/blue (BGR) bug fixed upstream, 2-hour soak test. | **rejected (Dec 19)**: 2D warping stretched the head on large moves ("giraffe neck"). Effects were more than the piece needed. The interface was kept. |
| W49 | Dec 3 | [Rejected: 2D "pop-out" head (lonely idle)](versions/2026-12-03_popout-2d-head-rejected/notes.md) | <img src="versions/2026-12-03_popout-2d-head-rejected/thumb.gif" width="160"> | When nobody watches she is "lonely": the head is masked and moved above the frame with a shadow and a scripted attract loop. GPU about 2 ms. | **rejected**: A flat cut-out moving out of the frame reads as a stretched neck or a sticker, not a 3D person. |
| W49 | Dec 3 | [Route: Blender pre-rendered "lonely" / "unstable" clips](versions/2026-12-03_v9-blender-popout-clips/notes.md) | <img src="versions/2026-12-03_v9-blender-popout-clips/thumb.gif" width="160"> | Blender renders 1280×800 clips of the painting on a wall. TD plays them when nobody is present. This follows the rule "heavy effects are pre-rendered, TD only plays them". | **backup**: Still based on stretching the 2D painting, and the switch between live AI and clip was visible. |
| W49 | Dec 3–4 | [Route: v11 TripoSR 3D + rig + empty-painting inpaint + state machine](versions/2026-12-03_v11-3d-and-state-machine/notes.md) | <img src="versions/2026-12-03_v11-3d-and-state-machine/thumb.gif" width="160"> | High-resolution public-domain scan, LaMa "empty painting", TripoSR image-to-3D re-run in A-pose, 21-bone rig, TD state machine LIVE → OMEN → UNSTABLE (digital rain) → EMPTY → slow restore. | **partly kept (ideas)**: TripoSR face too blurry and relief-like. The state machine sat on the rejected 2D head. |
| W50 | Dec 9–10 | [Route: v12 Tripo 3D model + painting projection](versions/2026-12-09_v12-tripo-3d-model/notes.md) | <img src="versions/2026-12-09_v12-tripo-3d-model/thumb.gif" width="160"> | Commercial Tripo model, cleaned in Blender (weld UV seams 69k → 43k vertices, fix the "Janus" back of the head), painting projected, 45° turn checked, idle slice pre-rendered. | **backup**: One frontal painting has no information for the side of the head, so there are stretched stripes and a blurry face. |
| W50 | Dec 10 | [Route: AI-generated "eruption" video for UNSTABLE](versions/2026-12-10_ai-video-eruption/notes.md) | <img src="versions/2026-12-10_ai-video-eruption/thumb.gif" width="160"> | A generated clip, "Mona Lisa escaping a digital frame", cut to 13 s with a mask (HAP + all-intra H.264) so TD can layer digital rain through it at 60 FPS. | **backup**: A fixed film, not interaction. The core of the piece is that her face follows yours. |
| W51 | Dec 17 | [v5 Node version + state machine with median dwell time](versions/2026-12-17_v2-state-machine-rejected/notes.md) | <img src="versions/2026-12-17_v2-state-machine-rejected/thumb.gif" width="160"> | LIVE → OMEN → UNSTABLE (digital rain) → EMPTY. UNSTABLE starts at the median dwell time from the anonymous visitor log (clamped 12–30 s). All states pass the automated test at TD 60 FPS. | **rejected (Dec 19)**: "Never 2D stretching (giraffe neck)." In motion the live head was stretched out of the body. VRAM 3.8–3.9 GB with background apps, over budget. |
| W51 | Dec 17 | [Route: AI-video keyframe chaining (K0–K8)](versions/2026-12-17_ai-keyframe-plan/notes.md) | <img src="versions/2026-12-17_ai-keyframe-plan/thumb.jpg" width="160"> | Plan: generate keyframes (lean out, grab the frame, empty painting), chain them with first/last-frame video generation, assemble idle/unstable loops with masks for TD. Built the master composition K0 and an automatic keyframe checker. | **paused**: The author wanted the live, face-following TD piece, not pre-made footage. |
| W51 | Dec 19 | [Route: v13 web version (browser)](versions/2026-12-19_web-version-v13/notes.md) | <img src="versions/2026-12-19_web-version-v13/thumb.jpg" width="160"> | Browser version (MediaPipe JS) for a laptop without a GPU, with the state flow, Chinese voice and subtitles. Live at rextsai0728.github.io/mona-frame. | **rejected (backup)**: "Not what I want." It can only swap prepared images; it cannot re-render her face live. |
| W51 | Dec 19 | [v6 Standalone v3: the neck fix](versions/2026-12-19_v3-standalone-neck-fix/notes.md) | <img src="versions/2026-12-19_v3-standalone-neck-fix/thumb.gif" width="160"> | Found the real cause of the "stretched head": a 16 px hard line in our background separation, not the AI. Replaced it with a smoothstep neck gradient and a lean build (portrait only, 1280×800). Yaw ±45°, roll ±38°. | **kept → base**: Kept. Remaining issues: side hair clipped on big turns, neck slightly long at 38° tilt. |
| W51 | Dec 19, 17:30 | [v7 BASELINE: live Mona Lisa in TouchDesigner](versions/2026-12-19_baseline/notes.md) | <img src="versions/2026-12-19_baseline/thumb.jpg" width="160"> | v3 + camera fix: the AI engine reads OBS Virtual Camera directly (by device name, with fallback to the real webcam if the picture freezes for 8 s), mirrored, gaze correction (camera sits above the screen). The author confirmed on real hardware: she follows, and the mouth (with teeth) works. | **current base**: This is the base. Every future change starts from a copy of it. |

**Hard rules that came out of these iterations** (each one cost a rejected version):
1. **No 2D stretching of the head** ("giraffe neck"). Turns must look like 3D, ±45° or more.
2. **The frame never bounces or zooms.**
3. **The camera always goes through OBS Virtual Camera**, selected by device name, never by index.
4. **Heavy effects are pre-rendered** (Blender / video). TouchDesigner only plays them and adds the interaction.

## Current architecture (baseline, Dec 19)

```mermaid
flowchart LR
  CAM[USB webcam] --> OBS[OBS Studio<br/>Virtual Camera]
  OBS -->|DirectShow, by device name<br/>fallback to webcam if frozen 8 s| ENG
  subgraph ENG["AI engine (lp_engine.py, separate Python process)"]
    MP[MediaPipe FaceMesh<br/>pose, blink, mouth] --> FLP[FasterLivePortrait<br/>TensorRT, ~8 FPS]
    FLP --> BG[bgsep: soft neck gradient<br/>+ clean background]
  end
  ENG -->|OSC 7020: face values| MOT[TouchDesigner<br/>motion CHOP: smoothing, gaze]
  MOT -->|OSC 7021: control| ENG
  ENG -->|Spout: RGBA frames| CMP[TouchDesigner<br/>compose TOP]
  MOT --> CMP
  CMP --> OUT[1280×800 @ 60 FPS<br/>Epson projector]
  CMP --> LAP[laptop preview<br/>+ status / warnings]
  ENG --> LOG[(anonymous visitor log<br/>dwell-time median)]
```

## Technical constraints
- **GPU:** NVIDIA RTX 3050 Laptop with **4 GB VRAM**. This is the main limit. The AI engine plus TD must stay under about 3.6 GB, and background apps (browsers, chat apps) can take 1.5–2 GB, so they are closed at the venue.
- **TouchDesigner Non-Commercial (2025.33230):** any TOP is at most **1280 px** on its longest side. The projector is a native 1280×800, so the output is built at 1280×800 directly.
- **Budget:** TD output 60 FPS (anything under 30 fails); TD effects + compositing ≤ 8 ms GPU per frame; LivePortrait about 8–9 FPS at best on this card; only one MediaPipe instance (inside the engine); real-time 3D ≤ 50k faces, no shadows.
- **Exhibition:** 6 hours a day for 2 weeks, so it must run 6 hours without crashes or memory leaks.

## Next steps
1. **Voice interaction plug-in.** Talk to her, with a separate process and its own GPU/CPU budget, so the portrait never drops frames.
2. **Plug-in "hub" architecture.** The baseline stays frozen. Features (voice, hair/neck fix, lonely idle, digital-rain "unstable" state) become plug-ins that can be switched on and off and tested on their own.
3. **6-hour stability test** at venue settings (power plan, GPU temperature, VRAM, FPS logging).
4. Hair/neck refinement (side hair on big turns, neck pivot on tilts) is already in testing. See `versions/2026-12-19_baseline/`.

## Credits and notes
- Painting: Leonardo da Vinci, *Mona Lisa* (public domain). The high-resolution source is the C2RMF scan via Wikimedia Commons.
- AI: [LivePortrait](https://github.com/KwaiVGI/LivePortrait) via [FasterLivePortrait](https://github.com/warmshao/FasterLivePortrait); MediaPipe; Blender; Tripo / TripoSR; LaMa.
- Built by the author with AI coding assistants (Claude Code locally; Claude and Gemini web for reviews and asset generation). Every result was verified on the local GPU.
- **Privacy:** no real person's face is published. Test clips of the author were used to drive the AI, but only the Mona Lisa output is shown, and driver panels are cropped out. No model weights, keys or personal data are included.
- Some `.toe` files are not included because they embed a third-party plug-in. The build scripts in `code/` recreate them. Missing videos are listed in [`RECORDING_TODO.md`](RECORDING_TODO.md).

---

## 繁體中文摘要（給本地老師）

**作品一句話：** 觀眾站在投影的蒙娜麗莎前，她會即時用「你的臉」轉頭、眨眼、張嘴、微笑（TouchDesigner 60 FPS＋LivePortrait AI）；沒人時她孤單地左顧右盼，你停留太久她就開始「失控」被數位雨侵蝕。

**迭代脈絡（11/29 → 12/19，共 17 步）：**
- **11/29** 紙偶版（MediaPipe 規則變形，順但像剪紙）→ 第一次接上 LivePortrait（擷取視窗，不穩）
- **11/30–12/01** 身體分層＋AI 頭 → 作品七 v7 頭部精修（**作者認定的「最初成功版」**）→ v1 獨立版（否決：畫框彈跳縮放）
- **12/02–12/04** v2 節點版：Python 只做 AI、其餘 TD 節點；23 種特效、畫廊、2 小時壓測（否決：大動作時 2D 伸頭）
- **12/03–12/17** 破框探頭路線：2D 探頭（否決：像貼紙）、Blender 預渲染、TripoSR/Tripo 3D 建模與投影（側臉沒資訊會拉條紋）、AI 生成影片與關鍵格（是影片不是互動）、狀態機＋觀眾停留「中位數」觸發失控（否決：長頸鹿脖子）
- **12/19** 網頁版（否決：不能即時重畫臉）→ **找到伸頭真因＝背景分離的 16px 硬線**，改柔和漸層 → **基底版**：AI 直接用名稱讀 OBS 虛擬攝影機、凍住自動切換、眼神修正、張嘴有牙齒，作者真機確認。

**硬性規則：** 不要 2D 拉伸頭部、畫框不彈跳縮放、鏡頭一律走 OBS 虛擬攝影機、重效果先預渲染。
**限制：** RTX 3050 筆電 4 GB VRAM、TouchDesigner 非商業版最長邊 1280（投影 1280×800）、展期每天 6 小時連續 2 週。
**下一步：** 語音互動外掛、外掛式 HUB 架構、6 小時穩定性測試。
