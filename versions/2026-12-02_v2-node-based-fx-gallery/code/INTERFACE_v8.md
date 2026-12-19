# v8 節點版 LivePortrait：共用介面（每個 agent 先讀；名稱不要改）
目標：Python 只做 AI（臉偵測＋動作萃取＋變形），其他全部在 TD 節點裡、看得到調得到。用途＝展覽（穩定＋FPS 優先），本週內完成。
使用者是大一 TD 初學者，回報用繁體中文白話。不寫 REPORT.md，最後回覆就是報告。
TD 版本 2025.33230（非商業版，解析度上限 1280）。GPU 4GB，AI 約 8–9 FPS，TD 端不能吃太多 GPU。

## 路徑
- TDH = C:/Users/21123/OneDrive/Desktop/Touch Designer/td_digital_human
- 引擎（Claude 主控寫）：TDH/tools/lp_engine.py
- build 模組（各自一個檔，函式 build(parent) → 回傳建立的 COMP）：
  - TDH/build/lp_nodes/motion_build.py（Agent A）→ /project1/motion
  - TDH/build/lp_nodes/compose_build.py（Agent B）→ /project1/compose
  - TDH/build/lp_nodes_build.py（主控）：呼叫兩者，建 cam/engine/osc/spout/window，存 toe
- 成品 toe：Desktop/Touch Designer/LivePortrait互動肖像/LivePortrait互動肖像_v2_節點版.toe
- 不准改：C:/FasterLivePortrait 任何檔、現有 v1 toe、TDH/tools/flp_*.py、TDH/build/ 現有檔。
- 無頭 TD 測試：`"C:/Program Files/Derivative/TouchDesigner/bin/python.exe" -I C:/Users/21123/project7_switch/v8_nodes/test/tdrun.py <你的測試腳本.py> <輸出資料夾> [timeout秒]`
  測試腳本在 TD 開檔時被 exec（/project1 是空的）；環境變數 T_OUT＝輸出資料夾；最後一定要寫 T_OUT/result.json 含 "stage":"done"（範例 v8_nodes/test/t_pn2.py）。用 run(..., delayFrames=N) 分段等 cook。每個 agent 用自己的輸出資料夾（v8_nodes/test/out_A_*、out_B_*）。
- TD 參數名表：v8_nodes/test/out_pn/result.json、project7_switch/v7/share/td_par_names_2025.33230.json（沒有 sharpenTOP、datatoCHOP）。不確定的參數名一定先查或無頭測。
- TD 坑：Select CHOP 參數是 chops；Constant CHOP 用 seq.const；Lag CHOP 會把多 sample 壓成 1；Ramp/GLSL/Script 會自動產生 docked DAT；annotateCOMP 存檔後會改名。

## 埠與資料流
```
cam(videodeviceinTOP) → spout_cam(syphonspoutoutTOP 'TD_Camera') → [lp_engine.py]
[lp_engine.py] → OSC UDP 7020 → /project1/osc_raw (oscinCHOP)  → motion COMP
motion COMP 內 oscoutCHOP → OSC UDP 7021 → [lp_engine.py]
[lp_engine.py] → Spout 'LP_Engine' (RGBA) → /project1/spout_engine (syphonspoutinTOP) → compose COMP → OUT → window
文字指令 TD→引擎 UDP 7010（quit / reload <path> / recenter / snap <path> / seg 0|1）；引擎→TD 文字狀態 UDP 7011（"status <文字>" / "error <文字>"）
```

## 引擎 → TD（OSC 7020，每個 AI 格一次，每個值一個 OSC message，位址如下，值都是 float）
OSC In CHOP 的頻道名＝位址（去不去掉開頭 "/" 由 Agent A 實測，用 Rename CHOP 統一成下面沒有斜線的名字）。
| 頻道 | 意義 / 單位 / 典型值 |
|---|---|
| r_face | 1＝這格有臉，0＝沒臉 |
| r_pitch r_yaw r_roll | 駕駛者頭部角度（度，FLP motion_extractor 原始，未平滑） |
| r_tx r_ty | 頭部位移（FLP kp 單位，平移量約 ±0.05） |
| r_scale | 頭部大小（FLP 原始，約 1.x） |
| r_mouth | 內唇距離 ÷ 臉長（閉嘴 ≈0.003、張最大 ≈0.13） |
| r_eye_l r_eye_r | 眼睛張開比例（張開 ≈0.32、閉 ≈0.06） |
| r_brow | 眉高比例（flp_head.brow_feat；放鬆約 0.4–0.6，挑眉 +0.03~0.08，因人而異） |
| r_e00x … r_e20z | FLP 表情 exp 21 點 × xyz ＝ 63 個（原始值） |
| s_lip | 照片本身的 FLP 嘴開合比（calc_lip_close_ratio；蒙娜麗莎 ≈0.004） |
| s_eye | 照片本身的眼開合比（兩眼平均；蒙娜麗莎 ≈0.36） |
| eng_state | 0 載入模型 1 等攝影機 2 找不到臉 3 運作中 4 錯誤 5 等照片 |
| eng_fps eng_ms | AI FPS、每格毫秒 |
| eng_frame | 格數計數 |
| eng_photo_ver | 照片前處理完成次數（變了 → compose 要重新讀 lp_prep 的 PNG） |

## TD → 引擎（OSC 7021，motion COMP 的 oscoutCHOP，每個 TD frame 送）
頻道名一定要完全照這個（引擎會去掉開頭 "/"）：
| 頻道 | 意義 |
|---|---|
| c_pitch c_yaw c_roll | 要套用的「絕對」角度＝基準＋處理後差值（度） |
| c_bpitch c_byaw c_broll | 基準角度（校正/重新定位時抓的 r_pitch…）。引擎算 R_new = R(c_*) · R(c_b*)ᵀ · R_照片 |
| c_tx c_ty | 位移差值（加到照片的 t 上；0＝不動） |
| c_scale | 縮放倍率（1＝照片原大小） |
| c_lip | 目標 FLP 嘴開合比（＜0＝不用 retarget）。建議 c_lip = s_lip + mouth01·(Mouthmax − s_lip)，Mouthmax 預設 0.55 |
| c_eye | 目標眼開合比（＜0＝不用）。建議 c_eye = s_eye·(1 − blink01) |
| c_e00x … c_e20z | 63 個表情差值（加到照片 exp 上；0＝照片原表情） |
沒收到任何 c_ 頻道時引擎用：角度/位移/表情 0、scale 1、lip/eye −1（＝照片靜止）。

## motion COMP 要做的數學（照 v7 調好的 HeadRunner 預設；全部用 CHOP 節點，必要時 Expression CHOP）
1. 基準（Hold CHOP 或 Constant）：按 Recenter、或臉消失 >2 秒後重新出現時，抓當下 r_pitch/yaw/roll/tx/ty/scale/brow/e*** 當基準。
2. 挑眉補償：pitch_fix = r_pitch + Browpitchk·max(r_brow − brow基準, 0)（Browpitchk 預設 35；FLP 會把挑眉讀成抬頭）。
3. 差值 × 增益：Rotpitch/Rotyaw/Rotroll 1.0；角度軟限制 ±40（Limit CHOP clamp 即可）。
4. 位移：差值死區 0.018，×Moveamt 0.3。縮放：預設鎖定 c_scale=1（Scalefollow 0–0.3 可選）。
5. 表情差值 gain：眉 1,2 → ×Expbrow 1.0；嘴 6,12,14,17,19,20 → x,z ×Lipkeepxz 0.7、y ×Lipkeepy 0.3（再 ×Expmouth 1.0）；眼 11,13,15,16,18 → ×0（眼交給 c_eye）；其他 ×1。
6. 平滑：Filter CHOP type=oneeuro（角度/位移、表情、嘴眼各一組，參數 Smoothrot/Smoothexp 可調）。注意引擎值每 ~110ms 才變一次（階梯狀）。
7. 嘴眼眉 0..1：mouth01=clamp((r_mouth−Mouthclosed)/(Mouthmaxr−Mouthclosed))，死區 <0.08→0；blink01 由 r_eye_l/r 對 Eyeopen/Eyeclosed；brow01 由 Browrest/Browmax。預設 Mouthclosed 0.003、Mouthmaxr 0.13、Eyeopen 0.32、Eyeclosed 0.06、Browrest/Browmax 用基準 +0 / +0.06。
8. 沒臉（r_face=0）：所有差值 Lag 回 0、c_lip/c_eye 回照片值（肖像回到靜止，不要卡住）。
9. 校正（頁「校正」）：Calibstart → 4 步各 2 秒：①放鬆閉嘴正視 ②嘴張最大 ③眉挑最高 ④閉眼 → 寫回 Mouthclosed/Mouthmaxr/Browmax/Eyeclosed/Eyeopen；Calibprompt（字串參數，給 compose 顯示）；存/讀 JSON C:/td_envs/flp_tmp/profiles_td/<名字>.json。
10. 輸出：motion/out_norm（nullCHOP：face, mouth01, blink01, brow01, pitch, yaw, roll 處理後），給 compose 特效用。

## Spout 'LP_Engine'（引擎 → TD）
RGBA，照片解析度（蒙娜麗莎 687×1024）：RGB＝FLP 變形後貼回整張照片（out_org）；A＝每格頭部分割遮罩（MediaPipe，已乘水平衰減；seg 關閉時 A=255）。可能上下顛倒 → compose 內放 Flip 開關（參數 Flipy）。

## 照片前處理 PNG（引擎載入照片時寫一次）C:/td_envs/flp_tmp/lp_prep/
photo.png（引擎實際用的照片 RGB）、clean_bg.png（把頭挖掉補好的乾淨背景 RGB）、zone.png（灰階：允許肖像變動的區域＝脖子以上×FLP 貼回範圍）、fill.png（灰階：頭髮露出區要用 FLP 自己背景的權重）。eng_photo_ver 變了就 reload。

## compose COMP 要做的（照 v7 flp_bgsep.compose + flp_post）
m = (A + (1−A)·fill·Bgfill) · zone → Blur（Feather px，預設 12）；結果 = 引擎RGB·m + clean_bg·(1−m)（Matte TOP）。Bgsep 開關關閉時直接用引擎 RGB。
後製：銳化（Blur＋差值 unsharp，Postsharp 0.5）、Level/HSV 校色。展場特效（Fxmode 選單，預設 none）。UI：狀態字（引擎 eng_state / 文字狀態、校正提示 op('/project1/motion').par.Calibprompt）、沒臉時的引導字「請看鏡頭」。輸出 compose/out1 → /project1/OUT。
