# 《框界視域》蒙娜麗莎互動肖像｜迭代紀錄
n> English version: [README.md](README.md)

> 作者：蔡宗和　紀錄期間：2026/11/17 – 2026/12/19　整理：2026/12/20

## 作品簡介

觀眾站到投影前，蒙娜麗莎會用 AI 依照觀眾的表情與轉頭「重畫」自己：觀眾眨眼她眨眼、觀眾笑她也笑。沒有人的時候她孤獨地左顧右盼；有人看太久，她會被數位雨侵蝕而失控，人走後再慢慢修復回油畫。這是展覽《框界視域：即時手勢與演算法生成互動展》中的一件作品，想談的是「畫框」與「被機器拿走的臉」。下面是從最粗糙的紙偶版，一路到 12/19 定為基底版的完整過程，包含被否決的路線。

## 迭代時間軸

★＝那一週的代表版本。週次為 ISO 週（週一到週日）。點版本名可看細節、截圖、短片和該版的 TouchDesigner 檔。

| 週次 | 日期 | 版本 | 做法（一句話） | 結果與原因 | 縮圖 |
|---|---|---|---|---|---|
| W47 | 11/17–11/23 | [前導：矩陣「數位雨」特效](weeks/W47_1117_matrix-rain/) | 把 p5.js 作品（FaceMesh＋矩陣雨）移植到 TouchDesigner，做成可教學的矩陣特效套件。 | **保留（當模組）**：這時還沒有蒙娜麗莎；但這套數位雨後來變成「肖像失控被數位雨侵蝕」的視覺。 | （只有文字/toe） |
| W48 | 11/29 | [第一版蒙娜麗莎：MediaPipe「紙偶」](weeks/W48a_1129_paper-puppet/) | MediaPipe 讀觀眾的臉 → 把蒙娜麗莎圖片切成「紙偶」跟著歪頭、眨眼、張嘴、靠近變大。 | **否決**：沒有 AI 重畫，看起來是剪紙在晃；12/19 重測時「跑出來沒東西」（MediaPipe 與鏡頭搶用）。 | （只有文字/toe） |
| W48 | 11/29 | [轉向：第一次接上 AI（FasterLivePortrait）](weeks/W48b_1129_flp-first/) | 在本機裝 FasterLivePortrait（TensorRT），讓 AI 依照觀眾表情「重畫」肖像，再用螢幕擷取送進 TD。 | **保留（方向）**：AI 重畫的表情遠比紙偶自然，從此主線改成 LivePortrait。 | （只有文字/toe） |
| W49 | 11/30 | [AI 肖像放進「作品七」替身場景＋離線品質測試](weeks/W49a_1130_work7-avatar/) | 把 AI 頭像透過 Spout 傳進 TD，疊在分層身體上；同時用官方範例影片離線測試 AI 的表情品質。 | **過渡**：能動了，但脖子有暗縫、頭和身體是兩張圖拼的。 | <img src="assets/thumbs/W49a_1130_work7-avatar.jpg" height="90"> |
| W49 | 12/01 | [★ 作品七 v7「頭部精修」（使用者選定的最初成功版）](weeks/W49b_1201_v7-head-refine/) | 自己寫 flp_head / flp_expr / flp_bgsep 三個模組：修挑眉被誤判成抬頭、嘴型曲線、背景分離加速 7 倍。 | **保留**：第一次「跟著我的臉、頭沒被拉長」，12/19 回頭比較時被選為最初成功版。 | <img src="assets/thumbs/W49b_1201_v7-head-refine.jpg" height="90"> |
| W49 | 12/01 | [LivePortrait 互動肖像 v1（獨立作品）](weeks/W49c_1201_lp-v1-standalone/) | 把肖像從作品七拆出來變成獨立作品：畫框＋狀態字＋鏡頭凍住警告，TD 58 FPS / AI 8 FPS。 | **否決**：畫框會彈跳、放大縮小（像鏡頭推近），不是想要的「一幅安靜的畫」。 | <img src="assets/thumbs/W49c_1201_lp-v1-standalone.jpg" height="90"> |
| W49 | 12/02–12/03 | [v2「節點版」＋23 種特效＋2D 探頭破框](weeks/W49d_1203_v2-nodes/) | Python 只做 AI，其他全部改成 TD 節點（motion CHOP、compose TOP、畫廊、特效切換）；加「沒人時頭探出畫框」。 | **否決（破框）**：探頭是把 2D 頭部往上拉 → 變成「伸頭／長頸鹿脖子」，不是 3D 立體。 | <img src="assets/thumbs/W49d_1203_v2-nodes.jpg" height="90"> |
| W49 | 12/04 | [v11 狀態機：互動 → 預兆 → 失控數位雨 → 空畫](weeks/W49e_1204_v11-state-machine/) | 依本人訪談寫狀態機：孤獨待機（左顧右盼）、有人互動、停留超過中位數時間就被數位雨侵蝕、人走後慢慢修復。 | **過渡（敘事保留、畫面否決）**：敘事被保留；但互動狀態仍是 2D 變形的頭（12/19 試用時判定「伸頭」）。 | <img src="assets/thumbs/W49e_1204_v11-state-machine.jpg" height="90"> |
| W50 | 12/09–12/10 | [3D 路線：Tripo 建模＋綁骨＋原畫投影](weeks/W50a_1209_tripo-3d/) | 用 Tripo AI 從正面圖生成蒙娜麗莎上半身 3D 模型 → Blender 修後腦、綁骨架、把原畫投影上去轉頭 45°。 | **備案**：轉頭時側面貼圖拉條紋、臉變糊；品質不到展覽標準，而且要預渲染、不能即時跟臉。 | <img src="assets/thumbs/W50a_1209_tripo-3d.jpg" height="90"> |
| W50 | 12/10 | [AI 影片路線：失控「爆發」13 秒](weeks/W50b_1210_ai-video-eruption/) | 用 AI 影片模型生成蒙娜麗莎爆發成數位雨的片段，再去背、做遮罩給 TD 疊字雨。 | **備案**：很有衝擊力，但是固定影片、不能跟觀眾互動，人物也會變形走樣。 | <img src="assets/thumbs/W50b_1210_ai-video-eruption.jpg" height="90"> |
| W51 | 12/17 | [v2 節點版定稿嘗試＋AI 關鍵格](weeks/W51a_1217_v2-median-keyframes/) | v2 節點版加上中位數失控、畫框構圖 K0；另外試用 AI 生關鍵格 K1–K8 → 首尾格接成影片。 | **否決**：本人確認：頭仍是 2D 拉伸（長頸鹿脖子），不是要的 3D 立體；關鍵格影片又不能互動。 | <img src="assets/thumbs/W51a_1217_v2-median-keyframes.jpg" height="90"> |
| W51 | 12/19 上午 | [網頁版（讓老師的 Mac 也能開）](weeks/W51b_1219_web-version/) | 用瀏覽器 + MediaPipe 做簡化版，加中文語音與字幕，放在 GitHub Pages。 | **否決（留作備案）**：本人看了說「跟我要的不一樣」：少了 AI 重畫的質感 → 改回 TouchDesigner。 | <img src="assets/thumbs/W51b_1219_web-version.jpg" height="90"> |
| W51 | 12/19 下午 | [★ 現行基底版：獨立蒙娜麗莎 LivePortrait（v3 → 基底版）](weeks/W51c_1219_base-v3/) | 找到「伸頭」真因並修掉（脖子漸層太短＋背景一刀切），砍掉畫廊/特效/破框只留肖像；AI 直接讀 OBS 虛擬攝影機。 | **保留（基底）**：12/19 17:30 本人真機確認：會動、脖子沒有硬線、嘴巴能張能笑、眼神對。之後所有修改都從這版開副本。 | <img src="assets/thumbs/W51c_1219_base-v3.jpg" height="90"> |

### 一眼看懂的轉折

1. **紙偶 → AI 重畫**（11/29）：MediaPipe 紙偶太像剪紙 → 改用 FasterLivePortrait 讓 AI 重畫表情。
2. **一支大 Python → AI 與 TouchDesigner 分工**（12/02）：Python 只做 AI，動作平滑、合成、狀態機都改成 TD 節點，方便調整和教學。
3. **「探頭破框」三條路都失敗**（12/03 2D 破框、12/09 Tripo 3D、12/10 / 12/17 AI 影片）：2D 會伸頭、3D 品質不夠、影片不能互動。
4. **網頁版**（12/19 上午）：能在任何電腦跑，但失去油畫質感 → 否決。
5. **找到根本原因**（12/19 下午）：「伸頭」其實是脖子遮罩漸層只有 16 px、背景一刀切；「不會動」是 TD 讀 OBS 虛擬攝影機會凍住。修好後得到現在的基底版。

## 目前基底版架構（12/19）

```mermaid
flowchart LR
  CAM[筆電鏡頭] --> OBS[OBS 虛擬攝影機]
  OBS -->|OpenCV 依名稱讀取<br>讀不到 8 秒自動換實體鏡頭| ENG
  subgraph ENG[AI 引擎 lp_engine.py（Python）]
    MP[MediaPipe 臉部特徵<br>眨眼 / 嘴 / 頭的角度] --> FLP[FasterLivePortrait<br>TensorRT，約 8 FPS]
    FLP --> BG[flp_bgsep 背景分離<br>脖子 smoothstep 漸層]
  end
  ENG -->|OSC 7020：頭/眼/嘴數值| TD
  TD -->|OSC 7021：控制參數| ENG
  ENG -->|Spout：AI 畫面| TD
  subgraph TD[TouchDesigner 60 FPS]
    MO[motion CHOP<br>平滑、校正、待機動作] --> CO[compose TOP<br>貼回原畫、補背景]
  end
  TD --> OUT[1280×800 投影<br>Epson CO-W01]
  TD --> LAP[筆電畫面<br>狀態字 / 警告只在這裡]
```

- 硬體：ASUS 筆電、RTX 3050 Laptop（VRAM 只有 4 GB）→ 所有效果都要先算 VRAM（全部 < 3.6 GB）。
- TouchDesigner 非商業版解析度上限 1280 → 輸出直接做投影機原生 1280×800。
- 程式碼：[`code/`](code/)（只放基底版用到的程式，不含 AI 模型）。

## 下一步

- **語音互動**：觀眾可以和蒙娜麗莎對話（Gemini / ChatGPT API ＋中文語音），網頁版的 edge-tts 語音字幕可以沿用。
- **頭髮背景板**：大轉頭時側邊頭髮被切掉、歪頭 38° 脖子略長 → 已做離線修正提案（見 W51c 的比較圖），要真機驗證。
- **展場穩定**：每天約 6 小時、連續 2 週 → 6 小時不當機不漏記憶體的壓力測試、開機順序 SOP、匿名觀眾紀錄算停留中位數。
- 把「孤獨 → 互動 → 失控 → 修復」的敘事（W49e）接回基底版，但不再用 2D 拉伸。

## 這個 repo 怎麼整理的

- `weeks/WXX_日期_名稱/`：每一版一個資料夾（README、截圖、短片、該版 .toe）。
- `versions/`：12/19 先整理的英文版逐步紀錄（17 步，含更多測試短片與當時的程式片段）；每個 week 頁面底下都有連結。英文圖庫頁：[gallery_en.html](gallery_en.html)。
- `tools_rec/`：重錄短片的腳本（`record_all.ps1`：無頭 TouchDesigner＋測試影片，只存 OUT 畫面）。
- 影像隱私：只保留蒙娜麗莎輸出；所有真人驅動畫面都已裁掉。短片輸入使用作者事先錄好的測試影片，畫面上看不到。
- 沒放的東西：AI 模型、Python venv、Blender .blend（17 MB 以上）、原始大影片、任何金鑰。
- 網頁版是另一個 repo：[Rextsai0728/mona-frame](https://github.com/Rextsai0728/mona-frame)（備案）。

<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs';
document.querySelectorAll('pre code.language-mermaid').forEach(c => {
  const d = document.createElement('div'); d.className = 'mermaid'; d.textContent = c.textContent;
  (c.closest('div.highlighter-rouge') || c.closest('pre')).replaceWith(d);
});
mermaid.initialize({ startOnLoad: false }); await mermaid.run();
</script>
