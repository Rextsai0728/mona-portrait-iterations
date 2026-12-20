# W51 12/19 下午｜★ 現行基底版：獨立蒙娜麗莎 LivePortrait（v3 → 基底版）

[← 回總表](../../)

**做法**：找到「伸頭」真因並修掉（脖子漸層太短＋背景一刀切），砍掉畫廊/特效/破框只留肖像；AI 直接讀 OBS 虛擬攝影機。

**結果**：保留（基底） — 12/19 17:30 本人真機確認：會動、脖子沒有硬線、嘴巴能張能笑、眼神對。之後所有修改都從這版開副本。

## 細節

- 「伸頭／砍頭」真因：flp_bgsep 頸部過渡只有 0.18×臉高（約 16 px 硬線），clean_bg 又在脖子一刀切 → 改成 smoothstep 從下巴到 1.1×臉高、挖洞只到下巴並漸層。
- 「不會動」真因：TD 的 videodevicein 讀 OBS 虛擬攝影機只拿到第一格就凍住 → 引擎改用 OpenCV 直接讀 OBS（用名字找裝置），讀不到 8 秒自動換實體鏡頭；老師電腦沒有 OBS 也能跑。
- 眼神修正（鏡頭在上方 → 原本眼睛往下看）：gaze_1219.json 可熱更新。
- 驗收：TD 59.9 FPS、AI 5–9 FPS、yaw ±45°、roll ±38°、嘴巴會動；殘留：大轉頭時側邊頭髮被切、歪 38° 脖子略拉長（`hair_proposal_compare.jpg` 是修正提案）。
- 圖：`v3_neck_test_sheet.jpg`（轉頭/歪頭/張嘴 6 格）、`v3_mouth_closed_open.jpg`（閉嘴 vs 張嘴）。
- 檔案：`mona_base_1219.toe`（基底版）、`mona_standalone_v3_1219.toe`（v3 原始）；程式在 repo 的 `code/`。

**學到**：不要一直換路線，要找根本原因：伸頭不是「2D 不行」，而是遮罩漸層寫錯了。

## 影像紀錄

<video src="rec_base_1219.mp4" controls muted loop playsinline width="480"></video>

`rec_base_1219.mp4` 12/20 用 TouchDesigner 無頭模式打開基底版 toe 錄的 OUT 輸出（1280×800 中間裁切）；輸入是作者事先錄的測試影片（不顯示），約 2 倍速。

![hair_proposal_compare.jpg](hair_proposal_compare.jpg)

![v3_mouth_closed_open.jpg](v3_mouth_closed_open.jpg)

![v3_neck_test_sheet.jpg](v3_neck_test_sheet.jpg)


### 英文詳細紀錄：[2026-12-19_v3-standalone-neck-fix](../../versions/2026-12-19_v3-standalone-neck-fix/notes.md)

<video src="../../versions/2026-12-19_v3-standalone-neck-fix/engine_test_24s.mp4" controls muted loop playsinline width="400"></video>

`engine_test_24s.mp4`


### 英文詳細紀錄：[2026-12-19_baseline](../../versions/2026-12-19_baseline/notes.md)


## TouchDesigner 檔

- [`mona_base_1219.toe`](mona_base_1219.toe)
- [`mona_standalone_v3_1219.toe`](mona_standalone_v3_1219.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
