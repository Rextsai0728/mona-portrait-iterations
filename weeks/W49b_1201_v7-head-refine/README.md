# W49 12/01｜★ 作品七 v7「頭部精修」（使用者選定的最初成功版）

[← 回總表](../../)

**做法**：自己寫 flp_head / flp_expr / flp_bgsep 三個模組：修挑眉被誤判成抬頭、嘴型曲線、背景分離加速 7 倍。

**結果**：保留 — 第一次「跟著我的臉、頭沒被拉長」，12/19 回頭比較時被選為最初成功版。

## 細節

- 關鍵修正（數字都是實測）：挑眉殘留 1.13° → 0.20°；大張嘴往上漂 +3.05° → +0.79°；背景分離 44.6 ms → 6.1 ms；AI 8.1–8.7 FPS、VRAM 約 2.2 GB。
- 建立 eval_portrait.py 客觀指標（A1–A12），發現舊量尺「永遠回報 0」的 bug——先驗量尺，再驗作品。
- 短片 `v7_mona_output_1201.mp4`：v7 演算法的蒙娜麗莎輸出（驅動者畫面已裁掉）。
- 檔案：`work7_v7_head_refine_1201.toe`（開 /project1/flp_portrait 的「啟用」＋OBS 虛擬攝影機，切到替身場景）。

**學到**：看到太完美或太奇怪的數字，先懷疑量尺。

## 影像紀錄

<video src="v7_mona_output_1201.mp4" controls muted loop playsinline width="480"></video>

`v7_mona_output_1201.mp4` 12/01 v7 演算法輸出（驅動者畫面已裁掉）。


### 英文詳細紀錄：[2026-12-01_work7-v7-head-refinement](../../versions/2026-12-01_work7-v7-head-refinement/notes.md)

<video src="../../versions/2026-12-01_work7-v7-head-refinement/official_vs_v7.mp4" controls muted loop playsinline width="400"></video>

`official_vs_v7.mp4`

<video src="../../versions/2026-12-01_work7-v7-head-refinement/v7_output.mp4" controls muted loop playsinline width="400"></video>

`v7_output.mp4`


## TouchDesigner 檔

- [`work7_v7_head_refine_1201.toe`](work7_v7_head_refine_1201.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。

> 這一版的 .toe 內建 [TouchDesigner/TDMCPSkills](https://github.com/TouchDesigner/TDMCPSkills)（TD MCP）外掛，為尊重原作者不在此重新散布；請到原 repo 取得。
