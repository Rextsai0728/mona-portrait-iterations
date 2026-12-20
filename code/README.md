# 基底版程式（2026-12-19）

[← 回總表](../)

只放「目前基底版」實際用到的程式；AI 模型（FasterLivePortrait / TensorRT 引擎）、Python 環境、測試影片都不在這裡。

| 檔案 | 在做什麼 |
|---|---|
| `build/lp_nodes_build.py` | 在 TouchDesigner 裡一鍵蓋出整個網路（`LP_LEAN=1` ＝ 只留肖像的基底版；`LP_TEACH=1` ＝ 教學版排版＋註解） |
| `build/lp_nodes/motion_build.py` | motion CHOP：把 AI 傳來的頭/眼/嘴數值做平滑、個人校正、眨眼修正、待機動作 |
| `build/lp_nodes/compose_build.py` | compose TOP：把 AI 畫的頭貼回原畫、補背景、只給筆電看的警告字 |
| `build/lp_nodes/gallery_build.py` | 換畫（多幅肖像）；基底版沒有啟用，但 build 會載入 |
| `build/lp_nodes/teach_build.py` | 教學版的排版與節點註解 |
| `tools/lp_engine.py` | AI 引擎：讀鏡頭（OBS 虛擬攝影機，讀不到自動換實體鏡頭）→ MediaPipe → FasterLivePortrait → OSC/Spout 傳給 TD；眼神修正、匿名觀眾紀錄 |
| `tools/lp_engine_rgbfix.py` | 修 FasterLivePortrait 把 BGR 當 RGB 餵 MediaPipe 的問題，再執行 lp_engine |
| `tools/flp_bgsep.py` | 背景分離；脖子用 smoothstep 長漸層（12/19「伸頭」的修正就在這裡） |
| `tools/flp_head.py` | 頭部姿態：挑眉不被誤判成抬頭、張嘴補償 |
| `tools/flp_expr.py` | 表情：嘴、眼的比例與曲線 |

通訊介面：OSC 7020（引擎 → TD：`r_*` 原始值、`eng_*` 狀態）、OSC 7021（TD → 引擎：`c_*` 控制）、Spout `LP_Engine`（AI 畫面）、UDP 7010/7011（指令/狀態）。

> 路徑寫死在作者電腦（`C:/FasterLivePortrait`、`C:/td_envs/...`），換電腦要改路徑並自行安裝 FasterLivePortrait。
