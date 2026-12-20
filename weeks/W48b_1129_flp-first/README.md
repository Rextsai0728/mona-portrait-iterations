# W48 11/29｜轉向：第一次接上 AI（FasterLivePortrait）

[← 回總表](../../)

**做法**：在本機裝 FasterLivePortrait（TensorRT），讓 AI 依照觀眾表情「重畫」肖像，再用螢幕擷取送進 TD。

**結果**：保留（方向） — AI 重畫的表情遠比紙偶自然，從此主線改成 LivePortrait。

## 細節

- 同一天下午轉向：FasterLivePortrait v1.8 裝在本機、建 9 個 TensorRT 引擎（光 warping 就 13 分鐘），估計 RTX 3050 4GB 可跑 8–15 FPS。
- TD 端先用最土的方法：screengrab 抓 AI 視窗 → 在紙偶版裡加一個「AI 版」開關（`dh_flp_test_1129.toe`）。
- 這版只能證明「接得起來」，畫面仍要靠 AI 視窗，還沒有截圖留存。

**學到**：先求「接通」再求漂亮；4GB 顯卡要量 VRAM，背景程式會偷吃。

## 影像紀錄

（這版沒有留下可公開的輸出畫面；需要鏡頭/MediaPipe 才會出圖，見上方說明。）


### 英文詳細紀錄：[2026-11-29_first-liveportrait-hookup](../../versions/2026-11-29_first-liveportrait-hookup/notes.md)


## TouchDesigner 檔

- [`dh_flp_test_1129.toe`](dh_flp_test_1129.toe)

> 這些 .toe 會引用作者電腦上的路徑（C:/td_envs、FasterLivePortrait 等），在別台電腦打開只能看節點結構，不會直接跑 AI。


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。

> 這一版的 .toe 內建 [TouchDesigner/TDMCPSkills](https://github.com/TouchDesigner/TDMCPSkills)（TD MCP）外掛，為尊重原作者不在此重新散布；請到原 repo 取得。
