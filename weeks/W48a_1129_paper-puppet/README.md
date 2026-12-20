# W48 11/29｜第一版蒙娜麗莎：MediaPipe「紙偶」

[← 回總表](../../)

**做法**：MediaPipe 讀觀眾的臉 → 把蒙娜麗莎圖片切成「紙偶」跟著歪頭、眨眼、張嘴、靠近變大。

**結果**：否決 — 沒有 AI 重畫，看起來是剪紙在晃；12/19 重測時「跑出來沒東西」（MediaPipe 與鏡頭搶用）。

## 細節

- 這是蒙娜麗莎第一次出現在作品裡。原本是「互動數位人」練習專案（Gemini agy 起頭、Claude 接手），分 stage0–5：環境檢查 → 臉部追蹤 → 紙偶變形 → 語音辨識 → Gemini 對話 → 語音合成。
- 紙偶變形：face_tx/ty/size、head_roll、blink、mouth_open 這幾個數值直接推動 TOP 變形，60 FPS 很順，但不像「畫活過來」。
- 同一天發現「鏡頭被搶」問題：改成 OBS 先抓實體鏡頭、開「虛擬攝影機」，TD 一律讀 OBS Virtual Camera（`dh_full_v3_obs`）。這個「鏡頭走 OBS」的規則一路沿用到現在。
- 檔案：`dh_full_v2_1129.toe`（直接開鏡頭）、`dh_full_v3_obs_1129.toe`（改讀 OBS）。需要鏡頭＋MediaPipe，沒有留下輸出截圖。

**學到**：鏡頭只能被一個程式獨佔 → 用 OBS 虛擬攝影機分享給所有程式。

## 影像紀錄

（這版沒有留下可公開的輸出畫面；需要鏡頭/MediaPipe 才會出圖，見上方說明。）


### 英文詳細紀錄：[2026-11-29_paper-puppet-mediapipe](../../versions/2026-11-29_paper-puppet-mediapipe/notes.md)


## TouchDesigner 檔

- [`dh_full_v2_1129.toe`](dh_full_v2_1129.toe)
- [`dh_full_v3_obs_1129.toe`](dh_full_v3_obs_1129.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。

> 這一版的 .toe 內建 [TouchDesigner/TDMCPSkills](https://github.com/TouchDesigner/TDMCPSkills)（TD MCP）外掛，為尊重原作者不在此重新散布；請到原 repo 取得。
