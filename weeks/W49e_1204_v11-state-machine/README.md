# W49 12/04｜v11 狀態機：互動 → 預兆 → 失控數位雨 → 空畫

[← 回總表](../../)

**做法**：依本人訪談寫狀態機：孤獨待機（左顧右盼）、有人互動、停留超過中位數時間就被數位雨侵蝕、人走後慢慢修復。

**結果**：過渡（敘事保留、畫面否決） — 敘事被保留；但互動狀態仍是 2D 變形的頭（12/19 試用時判定「伸頭」）。

## 細節

- 狀態：LIVE → 預兆（失控前 3 秒）→ UNSTABLE（數位雨＋字「別轉開視線」）→ EMPTY_WAIT（空畫框）→ 修復。驗收 TD 60 FPS、VRAM 3.1–3.3 GB。
- 失控時間＝匿名觀眾紀錄的「停留秒數中位數」（夾在 12–30 秒），展期中每天可更新。
- 截圖：`v11_states_sheet.jpg`（七個狀態一張圖）。
- 檔案：`LivePortrait_v2_nodes_1204_pre_v11.toe`（12/04 整合 v11 之前的存檔，也就是 12/19 的「候選 2 號：純跟臉」）。含 v11 的版本請看 W51a。

**學到**：先把作者的「故事」寫成狀態圖，再決定每個狀態要用什麼技術。

## 影像紀錄

![v11_states_sheet.jpg](v11_states_sheet.jpg)


### 英文詳細紀錄：[2026-12-03_v11-3d-and-state-machine](../../versions/2026-12-03_v11-3d-and-state-machine/notes.md)

<video src="../../versions/2026-12-03_v11-3d-and-state-machine/rig_test.mp4" controls muted loop playsinline width="400"></video>

`rig_test.mp4`

<video src="../../versions/2026-12-03_v11-3d-and-state-machine/triposr_turntable.mp4" controls muted loop playsinline width="400"></video>

`triposr_turntable.mp4`


## TouchDesigner 檔

- [`LivePortrait_v2_nodes_1204_pre_v11.toe`](LivePortrait_v2_nodes_1204_pre_v11.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
