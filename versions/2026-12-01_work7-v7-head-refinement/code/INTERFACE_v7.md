# v7 頭部精修：共用介面（每個 agent 先讀；名稱不要改）
完整需求：C:/Users/21123/project7_switch/v7/TASK_v3.md。使用者是大一 TD 初學者，回報繁中白話。不寫 REPORT.md（使用者要最後才寫報告），最後回覆就是報告。
規則：不改 C:/FasterLivePortrait 任何檔案；額外套件只能 pip --target C:/td_envs/flp_extra（FLP venv 的 pip.ini 有壞 proxy：用系統 python `pip download --python-version 3.10` 到 C:/td_envs/flp_extra_dl 再離線裝）；不下載新 AI 模型（要的話停下來寫在回覆）；AI FPS 不能掉到 8 以下（目前 ~9 FPS，GPU 4GB）；能放 CPU 就放 CPU。
TDH = C:/Users/21123/OneDrive/Desktop/Touch Designer/td_digital_human
現有：TDH/tools/flp_bridge.py（直接呼叫 FLP pipeline；備份 flp_bridge_v2_backup.py）。FLP pipeline：C:/FasterLivePortrait/src/pipelines/faster_live_portrait_pipeline.py（run() 第 482 行、_run() 第 309 行）。FLP python：C:/FasterLivePortrait/venv/python.exe（cwd 要是 C:/FasterLivePortrait）。照片 C:/td_envs/flp_tmp/mona1024.jpg（687x1024）。測試駕駛影片（使用者的 drive_test.mp4 還沒錄）：先用 C:/Users/21123/project7_switch/v5/flp/runs/wcam_d13.mp4、d0_moves.mp4 與 C:/FasterLivePortrait/assets/examples/driving/*.mp4。
## 模組分工（各自一個檔，放 TDH/tools/，bridge 由主控 Claude 接）
1. flp_head.py（agent head）：class HeadRunner(pipe, params)
   - .run(frame_bgr, img_src, src_info, first_frame=False, expr=None) → (dri_crop, out_crop, out_org, info)；取代 pipe.run（照原始碼複製 run/_run 再加 hook，不改 FLP 檔）。
   - P1 穩定裁切框（重新定位時決定、之後極慢跟隨）、t 乘 move_amt＋死區＋z 固定；P2 scale 鎖定（scale_follow 扣 pitch 影響）、pitch 超過 ±25° 柔和壓縮；pitch/yaw/roll/t/scale/exp 各自 One Euro 平滑。
   - expr（可為 None）：Expr 物件（見 2），HeadRunner 每幀呼叫 expr.update(lmk_crop_driving, src_lmk) 拿到目標 eye/lip ratio，強制用 FLP 的 lip/eye retargeting 指定開合（lip/eye 部位不用駕駛 exp 差值）；眉毛用 exp 幅度 exp_brow。
   - .recenter()：重設裁切框與基準姿勢（不清校正）。info dict 至少有 pitch,yaw,roll（度）、t、scale、mouth_open、eye_open、brow、face_found。
2. flp_expr.py（agent expr）：class Expr(params, profile)
   - 從 FLP 203 點 landmark（lmk_crop）算 mouth_ratio＝內唇上下距離÷臉長、eye_ratio（左右）、brow_ratio（眉到眼÷臉長）；校正 profile json：{mouth_closed, mouth_max, eye_open, eye_closed, brow_rest, brow_max}；open = clamp((r−closed)/(max−closed),0,1)，死區 <0.08→0。
   - .update(lmk_crop, src_lmk) → dict(mouth=0..1, eye_l, eye_r, brow=0..1, lip_ratio_target, eye_ratio_target)（target 是要餵 FLP retarget_lip/retarget_eye 的格式；0＝原畫本來嘴型/眼型，1＝mouth_max 參數）。
   - 校正狀態機：.calib_start()；.calib_step(lmk_crop, now) 回傳 (prompt_text, countdown, done)：① 放鬆閉嘴正視 ② 嘴張最大 ③ 眉毛挑最高 ④ 閉眼，每步 2 秒；完成存 C:/td_envs/flp_tmp/profiles/<name>.json。load/save/list profiles；沒校正用預設值＋提示。
3. flp_bgsep.py（agent bgsep）：class BgSep(params)
   - .prepare(src_img_rgb, src_info)：載入照片時跑一次（CPU）：頭＋頭髮＋脖子遮罩（MediaPipe selfie multiclass 或 FLP 已有資料）、乾淨背景（cv2.inpaint 把頭挖掉補背景）、脖子下緣漸層到原圖身體。
   - .compose(out_org_rgb, out_crop_rgb, src_info) → rgb：每幀 乾淨背景 ＋ FLP 輸出×頭部遮罩（每幀遮罩要跟著頭動：CPU 分割或其他便宜方法，羽化 feather px），肩膀以下用原圖。.head_mask_last 給 eval 用。要先查作品七 toe 裡矩陣特效怎麼分離人物和背景（Desktop/Touch Designer/作品七_體感互動/作品七_體感切換_v6_FLP肖像.toe 的 /project1/matrix_fx、stage1_face/MediaPipe Detectsegments）。
4. tests/eval_portrait.py（agent eval）＋ tests/record_drive.py：見 TASK_v3 第 1、6 節。
## 參數名（bridge 的 params dict；TD 用 UDP 7010 `set <name> <value>` 改；全部模組直接讀 params[...]）
rot_pitch 1.0, rot_yaw 1.0, rot_roll 1.0, move_amt 0.3, scale_follow 0.0, exp_brow 1.0, exp_eye 1.0, exp_mouth 1.0, mouth_max 0.8, smooth_rot 1.0, smooth_exp 1.0（One Euro min_cutoff 倍數，大＝更平滑）, bgsep 1, feather 12, debug 0, profile "default"
其他 UDP 指令：`calib start`、`profile load <name>`、`profile save <name>`、`recenter`（=recalibrate）。

## 進度（用量用完時，2026-11-30 晚）
- 已完成：flp_bridge_v2_backup.py 備份；tools/flp_ui.py（中文大字引導、除錯框、提示，已測）；build/flp_portrait_build.py 已加「精修」「校正」頁＋set/calib/profile 指令同步（v6 版備份在 v7/integrate/flp_portrait_build.v6.py；還沒在 TD 跑過）。
- 4 個 agent（head/expr/bgsep/eval）收尾中，各自模組在 TDH/tools/flp_head.py、flp_expr.py、flp_bgsep.py、TDH/tests/。
- 還沒做：bridge 接 HeadRunner/Expr/BgSep＋處理 set/calib/profile 指令＋overlay；重蓋 COMP、存 v7 toe；使用者錄 tests/drive_test.mp4（record_drive.bat）；eval 跑驗收；講義 liveportrait_stage7_精修.md。
- bgsep 回報：flp_bgsep.py 寫好但完全沒跑過。預設 method='diff'（靜態頭遮罩膨脹 6px＋輸出與原圖差異 >6/255），'static' 備用；用 mediapipe 舊版 selfie_segmentation（沒驗證是否要下載），失敗退回 GrabCut；脖子線 0.35/0.25 臉高要看圖確認。矩陣特效本身沒用 AI 分割（亮度＋478 點臉輪廓 feat_mask）；crayon_v2 才用 MediaPipe selfieMulticlass。待做：跑 d0_moves 量 A5/A6/A7＋ms。
- expr 回報：flp_expr.py 可執行（update、校正狀態機、profiles 都跑過 landmark），還沒產生輸出圖驗證。重點：eye_l/eye_r 是「閉合度」（1=閉眼）；c_d 要傳純量（原版 1x2 開 eye_retargeting 會 reshape 出錯）；原版 retarget 分支在 relative_motion 會丟掉姿勢 → HeadRunner 要：x_d_new 照常算，但嘴 exp 索引 [6,12,14,17,19,20]、眼 [11,13,15,16,18] 用 x_s_info['exp']，再加 lip/eye delta，最後 stitching。蒙娜麗莎 lip 0.004、eye 0.381/0.334。預設 profile：mouth_closed 0.003 max 0.13、eye_open 0.32 closed 0.06、brow 0.115/0.145。params mouth_max 0.8 可能太大（試 0.5–0.6）。眉毛自動選點待用 v7/expr/out/mona_idx.jpg 確認。
- eval 回報：tests/record_drive.py/.bat（ASCII、cam 1、3s 倒數＋30s，沒實際跑過）、tests/eval_portrait.py（--drive --profile --out --mode baseline|v7 --segments）。baseline d0_moves（段落硬切，只證明能跑）：A1 位移 8.96%、A2 5.2%、A3 閉嘴 0.0897 vs 原畫 0.0021（證實嘴微張）、A10 6.0 FPS（GPU 被搶）。A5–A7 對 baseline 量法無意義（要用 BgSep 遮罩）。203 點分區：左眼 0–23、右眼 24–47、嘴 48–107（內唇 90/102）、輪廓 108–144、眉 145–184、鼻 185–202。⚠ eval 的 mouth_ratio 分母（輪廓頂→下巴）跟 flp_expr（眼嘴距×2.6）不同 → 要統一。
- head 回報：flp_head.py 可執行（d0 前 40 格三種模式冒煙通過，expr 版嘴有張、paste back 正常），P1/P2 數字與 FPS 沒量（測試 print 要 flush=True）。P1 實際原因：每格用全部 203 點（含眉毛）重算裁切框 → 挑眉框上移變大。修法：只跟眼角＋鼻子錨點、死區 6%、5%/30% 跟隨。自組 x_d = s·(x_c·R+exp)+t ＋ (eye+lip delta)×scale 比例 → stitching → warp；有 expr 時嘴/眼 exp 增益 0。info 有 lmk_crop/src_lmk/bbox/pitch_raw…；.last_bbox、.recenter()。
## 下一步順序
1. 統一 mouth_ratio 分母（eval vs expr）。2. bridge 接 HeadRunner＋Expr＋BgSep＋flp_ui＋set/calib/profile 指令。3. eval --mode v7 跑 d0_moves/wcam_d13，看 A1–A7、FPS，修。4. 重蓋 COMP（build 已改）、存 v7 toe、測手勢。5. 使用者錄 drive_test（record_drive.bat）→ 正式驗收。6. 講義。

## 進度（2026-12-01 06:00）
- 完成：步驟 1（eval 臉長＝flp_expr 眼嘴距×2.6）；步驟 2 bridge 接好（set/calib/profile/recenter/snap，integrate/test_bridge_v7.py 無頭測過；V7_DEFAULTS 多 bgsep_method）；步驟 4 v7 toe＝作品七_體感互動/作品七_體感切換_v7_頭部精修.toe（手勢 0→1→2→0 過；Profiles 選單不能 ['']）。bridge 單獨 AI FPS 7.7–8.8（含 debug 字）。
- bgsep：method seg 6–9 ms，臉框改 MediaPipe face_detection，shift-map inpaint，prepare ~4.8 s。
- head：P1 實因＝motion_extractor 把挑眉讀成抬頭（pitch −4~5°）→ brow 補償 BROW_PITCH_K=35（d10 A1 5.7→4.2% 仍未過）。A3/A4/A8/A10 過；A2 d10 過 d11 6.7% 未過。
- 下一步：① 使用者錄 drive_test → 正式驗收 ② 校正第③步量個人 K（pitch/眉高）存 profile ③ A2：依 pitch 微調 scale −0.25%/度 ④ 講義（Gemini 草稿 gemini_out/）⑤ Gemini web 包 gemini_web/live（問題 2–4）回來後套用。

## 進度（2026-12-01 07:00）— LivePortrait 已和作品七分開
- 正式專案：Desktop/Touch Designer/LivePortrait互動肖像/LivePortrait互動肖像_v1.toe（lp_standalone_build.py 產生；開檔自動啟用、載入中字、攝影機沒畫面警告、Esc/F/R）。07:00 已用新預設重蓋（Mouthmax 0.55）；舊版備份 project7_switch/lp_test/LivePortrait互動肖像_v1.before_rebuild.toe。
- v7「沒效果」原因：存檔時 Enable 關＋OBS 虛擬攝影機沒開。drive_test.mp4 是 OBS 佔位畫面（沒臉）→ 必須重錄。
- bridge 新增：flp_post.Post（銳化/邊緣校色，C agent）、合成搬到背景執行緒 async_comp=1（AI FPS 7.7→~8.2，wcam 720p 影片）、看門狗（TD 不見 bridge 自己結束）。head：嘴 exp 保留 lip_keep_xz 0.7 / lip_keep_y 0.3（笑容、嘟嘴回來），mouth_max 預設 0.55；個人化 brow_pitch_k 存 profile（B）。bgsep：bg_fill=1（頭髮露出區用 FLP 自己變形的背景，C）。
- 檔案整理（D）：作品七只留 作業繳交版本.toe（其他在 版本紀錄/），待刪除 3 個資料夾等使用者確認；清單 project7_switch/_整理清單_2026-12-01.md。繳交 toe 裡有殘留 /project1/_bootstrap（開檔報一行錯）。
- 外包回來（未套用，已解壓）：v7/returned/claude_web/claude_web_out/（SUMMARY.md：Q2_compose.BgSepV2＋Q3 遮罩穩定、Q4 身體跟著動、Q6 呈現點子；注意它是以 C 修改「前」的 flp_bgsep 為底，沒有 bg_fill）、v7/returned/gemini/head_motion_pack/（SUMMARY.md：BrowPitchDecoupler/Ridge、張嘴→pitch 串擾 +18.8°/單位、分通道 One Euro 表、21 點 exp 增益表、scale_comp 公式）。
- quality/official.mp4 是壞的（用了沒臉的 drive_test）→ 要用 wcam_d13 重跑 make_official.py。
## 下一步（照順序）
1. 使用者用真攝影機開 v1 toe 實測＋校正；重錄 drive_test（OBS 虛擬攝影機要先啟動）。
2. 讀過再套用 Gemini：Q5 分通道 One Euro（傳真實 dt）→ Q6 21 點 exp 增益（加參數開關、先預設關比較）→ Q2 Decoupler（含張嘴→pitch）取代固定 K。每步跑 eval wcam_d13 看 A1–A4/FPS。
3. 讀過再套用 Claude web：BgSepV2 合併 C 的 bg_fill（參數 bgsep_impl 切換），A/B 比 ms 與畫面；再 Q4 body_follow（參數 0–1，精修頁加滑桿）。
4. 重跑 official 對照；drive_test 正式驗收 A1–A12；講義 docs/liveportrait_stage7_精修.md。

- 07:25 official.mp4 已用 wcam_d13 重跑（352 格 0 miss）。Gemini 第二輪大任務（W1 對照、W2 頭部 v8、W3 合成 v8、W4 bridge/COMP v8、W5 講義 stage7/8、W6 走近甦醒 TD build、W7 驗收計畫）＝桌面 gemini_第二輪_v8大任務.zip（v7/share/gemini2/）。回來後解壓到 v7/returned/gemini_round2/，讀過再依 SUMMARY 套用。
- 07:35 Gemini 第三輪（X1 官方動作 pkl 解剖、X2 表情編輯器、X3 多畫作、X4 畫廊換畫、X5 強健性 Guard、X6 效能、X7 pytest、X8 stage9＋題庫＋投影片、X9 總整合）＝桌面 gemini_第三輪_v9任務.zip（v7/share/gemini3/）。回來 → v7/returned/gemini_round3/。

## 進度（2026-12-01 11:00）
- 6 個外包 zip 解壓：returned/gemini_round2（v8 W2–W7）、gemini_round3（v9 X1–X9）、gemini_v7pack（L1–L5）、gemini_v7live（P2–P4）；q1_q6 兩份相同＝returned/gemini/head_motion_pack。
- 備份：integrate/tools_backup_1201/（tools/*.py＋eval＋v1 toe）；Desktop LivePortrait互動肖像_v1.toe 設唯讀。
- 本機 agy 已停（使用者要 web 版）。改交 Gemini web 第四輪：桌面 gemini_第四輪_v10整合.zip（v7/share/gemini4/pack，TASK_第四輪_v10整合.md：以 current/ 為底同檔名合併 v8/v9＋run_sweep.py＋test_cpu.py＋APPLY.md）。回來 → returned/gemini_round4/，照 APPLY.md 套用、跑 run_sweep。
## 下一步
1. 等 outA/ALL_DONE.txt、outB/ALL_DONE.txt → Claude 抽查數字（重跑 1 組 eval）→ 若 V8_RECOMMENDED 確實較好，lp_standalone_build.py 改用 flp_bridge_v8 蓋 v2 toe。
2. 使用者真攝影機測＋重錄 drive_test（OBS 虛擬攝影機先開）→ W7 驗收 A1–A12。
- 11:15 第五輪 Y1–Y9（校正強化/錄影v2+segments/HTML報表/展場自檢/frames.csv動作分析/TD腳本核對+td_safe/作品集影片/展場文字/專題紀錄）＝桌面 gemini_第五輪_Y1-Y9.zip（share/gemini5/pack），全新檔不碰第四輪檔。回來 → returned/gemini_round5/。
- Claude 自做：無頭 TD 抓 62 種運算子參數名＋選單值 → share/td_par_names_2025.33230.json（test/t_parnames.py，可重跑）；核對 v8/v9 build 腳本：只有 lp_gallery_build_v9.py:55 triggerthreshold 錯（應 threshold）。兩個 zip 都附這份表。
- 11:40 v10（Gemini 第四輪）已套用到 TDH（備份 integrate/TDH_backup_v7_1201/）：改動全是加、test_cpu 12/12、TD 參數名 0 錯。GPU 消融掃描背景跑 → TDH/tests/results/sweep/sweep_table.md（log integrate/sweep_log.txt）。
- 第六輪 Z1–Z12（審查修正、假FLP模擬器+e2e、bridge重構v11、TD preset同步、展示特效、效能降級、fuzz、自動調參、參數對照、HTML講義站、參數schema）＝桌面 gemini_第六輪_Z1-Z12.zip（share/gemini6/pack，current＝v10 已套用版）。回來 → returned/gemini_round6/。sweep 數字要放進第七輪任務。
- 11:50 sweep 完成（TDH/tests/results/sweep/sweep_table.md）：A1 全不過(~0.035)、A3 閉嘴 0.11、A4 沒算出；scale_comp 沒接上（只宣告）；04/06/08–10 FPS 被本機 agy B 段搶 GPU 污染（chain.sh 殺 A 後自動跑 B，11:22 才發現殺掉；它的 *_v8/_v9 殘檔移到 agy4/leftover_in_TDH）。
- 第五輪 Y1–Y9 已套用 TDH（test_calib 5/5、report_html OK、healthcheck 可跑：VRAM 門檻太高、OBS 判斷錯）。
- 第七輪 R1–R10（給 Y 視窗；擁有 head/expr/calib/eval/sweep/healthcheck）＝桌面 gemini_第七輪_R1-R10.zip。回來 → returned/gemini_round7/。第六輪 Z 回來 → returned/gemini_round6/。
- 12:05 第六輪 Z 已套用（備份 integrate/TDH_backup_v10_1155/）：本機 test_cpu 13、e2e 43、fuzz 6、calib 5 全過。審查：--impl v11 是假的（沒分支）、Z3 像素差 0 是跟測試內參考管線比、e2e/param_gallery 全是模擬器。→ 第八輪 S1–S10（桌面 gemini_第八輪_S1-S10.zip，給 Z 視窗）。乾淨 GPU 重跑 sweep → TDH/tests/results/sweep_clean_v11/。
- 12:15 v11 回歸：flp_bgsep._find_mask_ori 只支援 dict（假 FLP），真 FLP list → eval 悄悄退回 baseline，第一次乾淨 sweep 12 組全同。已修（dict→_find_mask_ori_dict，list→v10 邏輯；eval 加 traceback）；CPU 測試 62 仍全過。乾淨 sweep 重跑中。給 Gemini 的補充：share/主管補充_1215.txt。
- 12:35 clean sweep done (share/sweep_clean_v11_table.md): v10_rec FPS 6.23 FAIL, only mouth_gamma helps A3, nothing helps A1, A4 still missing. Addendum 2 appended to share/主管補充_1215.txt.
- 12:50 品質重大發現：wcam_d13 只有 11.7 s、0–4 s 在講話 → eval 固定段落的 A1/A3/A4 無效（駕駛人閉嘴時輸出嘴 0.001 有閉上）。dump → share/dump_v7/。加量包：桌面 gemini_第七輪_R1-R18_加量.zip、gemini_第八輪_S1-S18_加量.zip（舊 R1-R10/S1-S10 zip 已刪）；主管補充_1215.txt＋sweep 表也放桌面。
- 13:20 R18+S18 已套用（備份 integrate/TDH_backup_v11_1305）。本機實測：/tmp 路徑寫死（已改）、test_switch_effect.py 空檔、e2e 43→7、contract --real CUDA tensor 失敗、eval 沒接 auto_segments、pass 欄錯；GPU v11_rec FPS 8.97 A1 0.030 A3閉嘴 0.0018 但 A4 半開誤差 0.164 不及格；無頭 TD：preset 同步沒作用、lp_show_fx_build op 未定義。第九輪：桌面 gemini_第九輪_給R視窗_T1-T16.zip、gemini_第九輪_給S視窗_U1-U16.zip。
- 13:35 Claude 用量到週三。交接：本機 agy 主管＝桌面 LP主管_交給Gemini.bat（agy_manager/prompt_manager.txt＋主管SOP.md；每次處理 Downloads 新 v13+ zip：備份→套用→CPU/GPU/無頭TD驗證→審查→打包下一輪到桌面→主管回報_*.txt）。週三回來：讀 agy_manager/審查_*.md 與 INTERFACE 最後進度。
