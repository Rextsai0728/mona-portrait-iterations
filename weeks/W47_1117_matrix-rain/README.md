# W47 11/17–11/23｜前導：矩陣「數位雨」特效

[← 回總表](../../)

**做法**：把 p5.js 作品（FaceMesh＋矩陣雨）移植到 TouchDesigner，做成可教學的矩陣特效套件。

**結果**：保留（當模組） — 這時還沒有蒙娜麗莎；但這套數位雨後來變成「肖像失控被數位雨侵蝕」的視覺。

## 細節

- 來源：自己在 OpenProcessing 的 sketch（攝影機＋FaceMesh＋矩陣雨），11/17 移植成 TD 專案，11/23 整理成「矩陣特效 初次嘗試」學習套件（完整版＋精簡版＋L01–L08 小課）。
- 同週也練了 MediaPipe 手勢/臉部追蹤（11/24），為之後「用觀眾的臉驅動肖像」打底。
- 檔案：`matrix_rain_1129.toe`（11/29 最後一次修改的版本）。需要攝影機才會有畫面，所以這週沒有輸出截圖；數位雨實際用在肖像上的樣子請看 W49e、W51a。

**學到**：非商業版 TD 解析度上限 1280；GLSL TOP 最多 3 個輸入要改 glslmulti；字型大小 ≠ 像素。

## 影像紀錄

（這版沒有留下可公開的輸出畫面；需要鏡頭/MediaPipe 才會出圖，見上方說明。）


### 英文詳細紀錄：[2026-11-06_prelude-matrix-text-portrait](../../versions/2026-11-06_prelude-matrix-text-portrait/notes.md)


## TouchDesigner 檔

- [`matrix_rain_1129.toe`](matrix_rain_1129.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
