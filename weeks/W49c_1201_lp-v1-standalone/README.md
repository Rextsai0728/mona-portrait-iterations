# W49 12/01｜LivePortrait 互動肖像 v1（獨立作品）

[← 回總表](../../)

**做法**：把肖像從作品七拆出來變成獨立作品：畫框＋狀態字＋鏡頭凍住警告，TD 58 FPS / AI 8 FPS。

**結果**：否決 — 畫框會彈跳、放大縮小（像鏡頭推近），不是想要的「一幅安靜的畫」。

## 細節

- `LivePortrait_v1_1201.toe`：開檔自動啟用、Esc/F/R 快捷鍵、AI 載入中畫面。
- 「沒效果」的常見真因：Enable 存檔時是關的、OBS 沒按「啟動虛擬攝影機」。→ 做了開機自檢清單。
- 截圖：`v1_loading.jpg`（AI 載入中）、`v1_ai_running.jpg`（AI 運作中）。

**學到**：作品的「鏡頭語言」也要被規格化：不要 zoom、不要彈跳。

## 影像紀錄

![v1_ai_running.jpg](v1_ai_running.jpg)

![v1_loading.jpg](v1_loading.jpg)


### 英文詳細紀錄：[2026-12-01_lp-v1-standalone](../../versions/2026-12-01_lp-v1-standalone/notes.md)

<video src="../../versions/2026-12-01_lp-v1-standalone/engine_v10_rec.mp4" controls muted loop playsinline width="400"></video>

`engine_v10_rec.mp4`


## TouchDesigner 檔

- [`LivePortrait_v1_1201.toe`](LivePortrait_v1_1201.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
