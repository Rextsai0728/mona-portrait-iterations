# W49 12/02–12/03｜v2「節點版」＋23 種特效＋2D 探頭破框

[← 回總表](../../)

**做法**：Python 只做 AI，其他全部改成 TD 節點（motion CHOP、compose TOP、畫廊、特效切換）；加「沒人時頭探出畫框」。

**結果**：否決（破框） — 探頭是把 2D 頭部往上拉 → 變成「伸頭／長頸鹿脖子」，不是 3D 立體。

## 細節

- 架構定型：引擎 lp_engine.py ⇄ OSC（7020/7021）⇄ TD 節點；這個「AI 和 TD 分工」到今天的基底版還在用。
- 2 小時壓力測試 0 錯誤、AI 8.5 FPS、VRAM 穩定；修了眨眼在低頭時誤判、FLP 把 BGR 當 RGB 餵 MediaPipe（紅藍對調）的大 bug。
- 23 種特效總覽 `fx_overview_23.jpg`；Blender 預渲染破框片段 `popout_2d_lonely_unstable_1203.mp4`（孤獨待機→失控）、`popout_2d_sheet.jpg`（B/C 格就是「伸頭」）。
- 檔案：`LivePortrait_v2_nodes_1203.toe`（瘦身前的完整版）。

**學到**：「探頭」如果只是 2D 拉伸，觀眾一眼就看出是假的 → 要 3D 或乾脆不做。

## 影像紀錄

<video src="popout_2d_lonely_unstable_1203.mp4" controls muted loop playsinline width="480"></video>

`popout_2d_lonely_unstable_1203.mp4` 12/03 Blender 預渲染的破框片段：孤獨探頭 6 秒 → 失控 6 秒（頭被往上拉＝伸頭）。

![fx_overview_23.jpg](fx_overview_23.jpg)

![popout_2d_sheet.jpg](popout_2d_sheet.jpg)


### 英文詳細紀錄：[2026-12-02_v2-node-based-fx-gallery](../../versions/2026-12-02_v2-node-based-fx-gallery/notes.md)

<video src="../../versions/2026-12-02_v2-node-based-fx-gallery/fx_slideshow.mp4" controls muted loop playsinline width="400"></video>

`fx_slideshow.mp4`

<video src="../../versions/2026-12-02_v2-node-based-fx-gallery/td_recording_2s.mp4" controls muted loop playsinline width="400"></video>

`td_recording_2s.mp4`


### 英文詳細紀錄：[2026-12-03_popout-2d-head-rejected](../../versions/2026-12-03_popout-2d-head-rejected/notes.md)

<video src="../../versions/2026-12-03_popout-2d-head-rejected/popout_lfo.mp4" controls muted loop playsinline width="400"></video>

`popout_lfo.mp4`


### 英文詳細紀錄：[2026-12-03_v9-blender-popout-clips](../../versions/2026-12-03_v9-blender-popout-clips/notes.md)

<video src="../../versions/2026-12-03_v9-blender-popout-clips/lonely_idle.mp4" controls muted loop playsinline width="400"></video>

`lonely_idle.mp4`

<video src="../../versions/2026-12-03_v9-blender-popout-clips/unstable.mp4" controls muted loop playsinline width="400"></video>

`unstable.mp4`


## TouchDesigner 檔

- [`LivePortrait_v2_nodes_1203.toe`](LivePortrait_v2_nodes_1203.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
