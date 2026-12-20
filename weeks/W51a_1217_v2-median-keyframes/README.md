# W51 12/17｜v2 節點版定稿嘗試＋AI 關鍵格

[← 回總表](../../)

**做法**：v2 節點版加上中位數失控、畫框構圖 K0；另外試用 AI 生關鍵格 K1–K8 → 首尾格接成影片。

**結果**：否決 — 本人確認：頭仍是 2D 拉伸（長頸鹿脖子），不是要的 3D 立體；關鍵格影片又不能互動。

## 細節

- `LivePortrait_v2_nodes_1217.toe`：含 v11 狀態機（V 鍵切換）與中位數失控（讀 visitor_log/live_limit.json）。
- 圖：`v2_1217_omen.jpg`（預兆）、`v2_1217_unstable.jpg`（失控數位雨）、`K0_keyframe.jpg`（關鍵格的畫框構圖底圖）。
- 使用者糾正：「絕對不要 2D 拉伸」、轉頭要 ±45–60°、要 3D 立體 → 這條規則寫進了專案的硬性要求。

**學到**：同一個問題（伸頭）出現三次，代表要回頭查「根本原因」，而不是一直換路線。

## 影像紀錄

![K0_keyframe.jpg](K0_keyframe.jpg)

![v2_1217_omen.jpg](v2_1217_omen.jpg)

![v2_1217_unstable.jpg](v2_1217_unstable.jpg)


### 英文詳細紀錄：[2026-12-17_v2-state-machine-rejected](../../versions/2026-12-17_v2-state-machine-rejected/notes.md)

<video src="../../versions/2026-12-17_v2-state-machine-rejected/states_live_unstable_empty.mp4" controls muted loop playsinline width="400"></video>

`states_live_unstable_empty.mp4`


### 英文詳細紀錄：[2026-12-17_ai-keyframe-plan](../../versions/2026-12-17_ai-keyframe-plan/notes.md)


## TouchDesigner 檔

- [`LivePortrait_v2_nodes_1217.toe`](LivePortrait_v2_nodes_1217.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
