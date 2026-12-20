# W49 11/30｜AI 肖像放進「作品七」替身場景＋離線品質測試

[← 回總表](../../)

**做法**：把 AI 頭像透過 Spout 傳進 TD，疊在分層身體上；同時用官方範例影片離線測試 AI 的表情品質。

**結果**：過渡 — 能動了，但脖子有暗縫、頭和身體是兩張圖拼的。

## 細節

- 作品七（企劃書的「方框手勢」作品）的第三個場景改成「替身」：身體分層＋AI 頭（`work7_v6_flp_portrait_1130.toe`）。
- 短片 `flp_offline_first_1130.mp4`：第一次離線跑 FasterLivePortrait 的蒙娜麗莎輸出（只裁出肖像，驅動影片是官方範例，已裁掉）。
- 同時研究了 LivePortrait、X-Portrait、HunyuanPortrait 等十多個開源方案，決定留在 LivePortrait（唯一能在 4GB 卡上即時跑）。

**學到**：做比較表再選工具；把輸出「拍成影片」才看得出抖動與接縫。

## 影像紀錄

<video src="flp_offline_first_1130.mp4" controls muted loop playsinline width="480"></video>

`flp_offline_first_1130.mp4` 11/30 第一次離線跑 AI 的輸出（只裁出肖像）。


### 英文詳細紀錄：[2026-11-30_work7-avatar-layered-head](../../versions/2026-11-30_work7-avatar-layered-head/notes.md)

<video src="../../versions/2026-11-30_work7-avatar-layered-head/baseline_ai_head.mp4" controls muted loop playsinline width="400"></video>

`baseline_ai_head.mp4`


## TouchDesigner 檔

- [`work7_v6_flp_portrait_1130.toe`](work7_v6_flp_portrait_1130.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。

> 這一版的 .toe 內建 [TouchDesigner/TDMCPSkills](https://github.com/TouchDesigner/TDMCPSkills)（TD MCP）外掛，為尊重原作者不在此重新散布；請到原 repo 取得。
