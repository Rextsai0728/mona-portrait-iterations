# teach_build.py — 蒙娜麗莎 LivePortrait「基底版（教學版）」後處理（Claude Code 2026-12-19 v2）
# 由 lp_nodes_build.py 在 LP_TEACH=1 時呼叫 apply(P)（P = /project1）。LP_TEACH 一定建立在 LP_LEAN 之上。
# 規則（使用者 12/19 硬性要求）：
#   • 一個節點配一個 note（annotate），固定放在節點「正下方」，並 dock 到節點（拖節點 note 會跟著走）
#   • note 跟任何節點 / note 至少留 40 px；放不下就把節點拉開（格子間距由 note 大小自動算）
#   • 每個 note 3–5 行；詳細補充在 Desktop/Touch Designer/蒙娜麗莎_基底版_教學/詳細補充_給講義網站.md
# 只做「看得懂」的事，不改 AI 行為、不改參數預設值（Camsource 預設 camobs 已由主 build 的 LEAN 處理）。
import math as _m

try:
    from td import *  # noqa: F401,F403
    import td
except Exception:      # 在 TD 外 import（產生 md 用）
    td = None

REMOVED = []
NW = 400          # note 寬
GAP = 40          # note 跟節點 / 其他 note 的最小間距
FS = 12

COL = {'p': (0.20, 0.24, 0.30), 'title': (0.12, 0.12, 0.12), 'readme': (0.36, 0.28, 0.10),
       'in': (0.22, 0.32, 0.46), 'eng': (0.46, 0.24, 0.24), 'mot': (0.22, 0.38, 0.28), 'com': (0.34, 0.26, 0.44),
       'out': (0.32, 0.32, 0.32), 'key': (0.38, 0.34, 0.18)}


def _tw(s):
    return sum(1.0 if ord(ch) > 0x2E80 else 0.55 for ch in s)


def _note_h(body, w=NW, fs=FS):
    cpl = max(6.0, (w - 30) / (fs * 1.15))
    lines = sum(max(1, int(_m.ceil(_tw(ln) / cpl))) for ln in body.split('\n'))
    return 52 + int(lines * fs * 1.75)


def _ann(parent, name, title, body, x, y, w, h, color, alpha=0.92, fs=FS):
    a = parent.create(td.annotateCOMP, name)
    try:
        a.name = name          # annotate 建立時 TD 會自動改名成 annotateN → 改回來
    except Exception:
        pass
    a.nodeX, a.nodeY, a.nodeWidth, a.nodeHeight = int(x), int(y), int(w), int(h)
    for k, v in (('Titletext', title), ('Bodytext', body), ('Bodyfontsize', fs), ('Titleheight', 26),
                 ('Bodywordwrap', True), ('Backcoloralpha', alpha),
                 ('Backcolorr', color[0]), ('Backcolorg', color[1]), ('Backcolorb', color[2])):
        if hasattr(a.par, k):
            try:
                setattr(a.par, k, v)
            except Exception:
                pass
    a.tags.add('lp_note')
    return a


EXTRA = {   # 沒有拉線的節點：第二行內文手寫
    'tick': '沒有拉線：由 Execute 的 onFrameStart 自動觸發。',
    'calib': '沒有拉線：par_exec / face_watch / 按 R、C 時呼叫它。',
    'par_exec': '沒有拉線：盯著 motion 自己的參數。',
    'par_cb': '沒有拉線：盯著 compose 自己的參數。',
    'post_sharp_pixel': 'dock 在 post_sharp 上；改了 post_sharp 會重新編譯。',
    'post_sharp_info': '紅字＝程式寫錯；正常是空白。',
    'eng_fallback': '沒有拉線：eng_in 找不到 AI 畫面時才用到。',
    'wait_bg': '文字來自 logic；AI 準備好後就不會再出現。',
}


def _flow(o):
    try:
        ins = [i.name for i in o.inputs if i is not None][:3]
        outs = []
        for c in o.outputConnectors:
            for cc in c.connections:
                if cc.owner.name not in outs:
                    outs.append(cc.owner.name)
        outs = outs[:3]
    except Exception:
        return ''
    if not ins and not outs:
        return ''
    return '資料：%s → 這裡 → %s' % ('、'.join(ins) or '（自己產生）', '、'.join(outs) or '（被別的節點讀取）')


def _fill(o, name, body):
    """每個 note 至少 3 行（標題＋2 行內文）：內文只有 1 行就補一行「資料從哪來往哪去」"""
    if len(body.split(chr(10))) >= 2:
        return body
    extra = EXTRA.get(name) or _flow(o) or '沒有拉線：由腳本或表達式讀取。'
    return body + chr(10) + extra


def _kill(comp, name, why):
    o = comp.op(name) if comp is not None else None
    if o is None:
        return
    REMOVED.append('刪除 %s（%s）' % (o.path, why))
    o.destroy()


def _kill_notes(comp):
    for a in [o for o in comp.children if o.OPType == 'annotateCOMP']:
        a.destroy()


# ---------------------------------------------------------------- 每個節點的 note（標題, 內文 2–4 行）
N_P = {
    'cam': ('cam｜TD 讀攝影機（現在關著）', '只有 engine 攝影機來源選「td」才會打開。\n讀 OBS 虛擬攝影機常只拿到第一格就凍住，\n所以預設改由 AI 直接讀 OBS。→ cam_fit'),
    'cam_fit': ('cam_fit｜統一成 1280×720', 'cam → 這裡 → spout_cam（td 模式才用）。\n解析度調大不會更準，只會多吃 GPU。'),
    'spout_cam': ('spout_cam｜把攝影機分享給 AI', 'Spout 名稱 TD_Camera，AI 在 td 模式讀它。\n跟 cam 一起：攝影機來源＝td 才打開。'),
    'engine': ('engine｜開關外部 AI 程式', '開檔自動啟動 lp_engine.py（等 20–40 秒）。\nAI 自己讀 OBS 虛擬攝影機 → 找臉、量動作、變形照片。\n點它看「運行狀態」「AI FPS」(正常 5–9)。\n攝影機來源預設 camobs；改了會自動重啟 AI。'),
    'osc_raw': ('osc_raw｜收 AI 量到的原始數字', 'AI ──OSC 7020──▶ 這裡 → motion。\nr_pitch 點頭 / r_yaw 轉頭 / r_roll 歪頭、\nr_mouth 張嘴、r_eye 眼睛、63 個表情點、eng_fps。'),
    'spout_engine': ('spout_engine｜收 AI 畫好的肖像', 'AI ──Spout「LP_Engine」──▶ 這裡 → compose。\nalpha 通道＝AI 算的頭部遮罩。'),
    'motion': ('motion｜把數字整理乾淨再送回 AI', 'osc_raw → 扣基準、放大縮小、限制、平滑\n→ c_* 控制值 ──OSC 7021──▶ AI（沒有拉線）。\nRotyaw 轉頭幅度 1.0：0＝不轉，1.5＝更誇張。\nSmoothrot 平滑 1.0：大＝穩但慢，小＝快但抖。'),
    'compose': ('compose｜把 AI 的頭貼回原畫', 'spout_engine ＋ 原畫背景 → 去背合成 → 銳化調色\n→ out1 給 live_fit；ui_preview 給 OUT_laptop。\nFeather 羽化 12：0＝接縫硬線，40＝頭邊半透明。'),
    'live_fit': ('live_fit｜等比放進 1280×800', 'compose → 這裡 → OUT。直式肖像置中、左右黑邊。\nFit 保持 fitbest，不能改成拉伸（作者規定）。'),
    'OUT': ('OUT｜投影的最終畫面', 'live_fit → 這裡 → window。沒有任何字。\n錄影、截圖也看這個。'),
    'window': ('window｜投影視窗', '顯示 OUT，自動開在 1280×800 的螢幕（投影機）。\n鍵盤 F 開全螢幕、Esc 關。'),
    'ui_sel': ('ui_sel｜取 compose 的 ui_preview', 'compose/ui_preview（有狀態字）→ 這裡 → OUT_laptop。'),
    'OUT_laptop': ('OUT_laptop｜筆電看的畫面', '跟 OUT 一樣，但下方多狀態字和【注意】警告。\n投影機不會出現這些字。'),
    'keys': ('keys｜鍵盤輸入', '按鍵 → keys_cb 決定要做什麼。\nTD 視窗要在前面（有焦點）才收得到。'),
    'keys_cb': ('keys_cb｜按鍵對應', 'F 全螢幕、Esc 關、R 重新抓基準、C 開始校正。\n想改按鍵就編輯這個文字。'),
    'start_exec': ('start_exec｜開檔時', '開檔 1 秒後自動打開投影視窗 window。'),
    'README_FIRST': ('README_FIRST｜說明全文（文字版）', '跟左邊 README 便利貼同內容，可以複製。\n更詳細的補充在資料夾裡的 詳細補充_給講義網站.md。'),
}

N_E = {
    'core': ('core｜所有動作的程式碼', 'start / stop / restart / recenter / watchdog。\n啟動：FLP 的 python 跑 lp_engine_rgbfix.py\n  --src 照片 --cam obs --seg 1。'),
    'parexec': ('parexec｜參數一改就叫 core', '啟用 → 啟動/停止；照片 → reload；\n攝影機來源 → 重啟 AI。'),
    'exec': ('exec｜開檔 / 關檔 / 看門狗', '開檔自動啟動 AI、關檔自動停止。\n每 2 秒檢查：AI 意外結束 → 自動重開。'),
    'status_in': ('status_in｜收 AI 的狀態文字', 'AI ──UDP 7011──▶ 這裡 → status_cb。\n例：status running / noface / error …'),
    'status_cb': ('status_cb｜翻成中文狀態', '寫到 engine 的「運行狀態」「最近報錯」。\n「最近報錯」不會自己清掉，可能是舊訊息。'),
}

N_C = {
    'state': ('state｜系統狀態數字', 'logic 每格寫入：W,H 輸出大小、src 畫面來源、\nbgsep 要不要去背、eng_ok AI 好了沒。\n很多節點用表達式讀它。'),
    'fx_ctrl': ('fx_ctrl｜臉部訊號（logic 寫）', '臉在不在、嘴、眉、靜止程度、甦醒程度。\n原本給特效用；教學版沒特效，logic 仍會寫。'),
    'logic': ('logic｜大腦（Python 只做判斷）', 'AI 在不在？要不要重讀照片 PNG？輸出多大？\n要顯示什麼字？→ 寫進 state / fx_ctrl。'),
    'tick': ('tick｜每格叫 logic 一次', '每一格開始時呼叫 logic.tick()，很便宜。'),
    'par_cb': ('par_cb｜按「重讀照片 PNG」時', 'Reloadprep / Prepdir / Enginetop 一改就通知 logic。'),
    'eng_fallback': ('eng_fallback｜黑色小圖（備用）', '找不到 AI 畫面時用它，避免報錯。'),
    'eng_in': ('eng_in｜選 AI 畫面', '讀參數 Enginetop（/project1/spout_engine）。\n→ eng_flip'),
    'eng_flip': ('eng_flip｜上下翻轉', 'Flipy 開＝翻轉（Spout 畫面倒過來時才開）。\n→ eng_rgb、eng_alpha'),
    'eng_rgb': ('eng_rgb｜只留顏色', 'alpha 補成 1。→ comp_matte、comp_sw'),
    'prep_photo': ('prep_photo｜原照片', 'lp_prep/photo.png（AI 換照片時寫）。\nAI 還沒好時先顯示它。→ src_switch'),
    'prep_clean_bg': ('prep_clean_bg｜挖掉頭的乾淨背景', 'lp_prep/clean_bg.png。頭轉開時露出的地方用它。\n→ comp_matte'),
    'prep_zone': ('prep_zone｜允許變動區', 'lp_prep/zone.png：白＝可以動（脖子以上）。\n→ m_zone'),
    'prep_fill': ('prep_fill｜頭髮補洞權重', 'lp_prep/fill.png。→ fill_amt'),
    'eng_alpha': ('eng_alpha｜AI 的頭部遮罩', '取 AI 畫面的 alpha：白＝AI 認為是頭。\n→ m_screen'),
    'fill_amt': ('fill_amt｜補洞強度', 'fill.png × Bgfill(1.0)。\nBgfill 0＝露出處用原畫背景，1＝用 AI 畫的。'),
    'm_screen': ('m_screen｜遮罩相加', '頭部遮罩 ＋ 補洞區（Screen 疊加）。→ m_zone'),
    'm_zone': ('m_zone｜限制只有脖子以上會動', '遮罩 × zone.png。→ m_feather'),
    'm_feather': ('m_feather｜羽化接縫', '模糊 Feather px（12）。\n0＝硬線；40＝很柔但頭邊半透明。→ comp_matte'),
    'mask_use': ('mask_use｜給銳化用的遮罩', '有 AI 畫面＋PNG 齊時用 m_feather，否則黑圖。\n→ post_sharp'),
    'comp_matte': ('comp_matte｜去背合成', '遮罩白→AI 畫面，黑→乾淨背景。\n輸入：eng_rgb、prep_clean_bg、m_feather。'),
    'comp_sw': ('comp_sw｜要不要去背', 'Bgsep 開（預設）＝用 comp_matte；\n關＝AI 整張畫面直接用（背景會跟著扭）。'),
    'wait_bg': ('wait_bg｜等待畫面', '「AI 肖像準備中…」連照片都沒有時顯示。'),
    'src_switch': ('src_switch｜選畫面來源', '0 等待畫面 / 1 原照片（AI 還沒好）/ 2 AI 合成。\n由 state 的 src 決定。→ res_fit'),
    'res_fit': ('res_fit｜統一輸出大小', '大小＝AI 畫面大小（最長邊 ≤1280）。→ 後製'),
    'post_blur': ('post_blur｜銳化用的模糊版', '→ post_sharp（銳化＝原圖＋強度×(原圖−模糊)）'),
    'post_sharp': ('post_sharp｜只銳化頭部', 'Postsharp 0.5：大＝更清楚但出現白邊顆粒；\n0＝不銳化。→ post_level'),
    'post_sharp_pixel': ('post_sharp_pixel｜銳化的 GLSL 程式碼', '一般不用改。'),
    'post_sharp_info': ('post_sharp_info｜GLSL 錯誤訊息', 'post_sharp 變紅時看這裡。'),
    'post_level': ('post_level｜亮度 / 對比', 'Brightness、Contrast（1.0）配合投影現場調。\n→ post_hsv'),
    'post_hsv': ('post_hsv｜飽和度', 'Saturation 1.0：大＝顏色濃，0＝黑白。\n→ out1、ui_over'),
    'ui_text': ('ui_text｜狀態字', '黑底白字，內容由 logic 寫（AI 狀態、校正提示、\n攝影機警告）。→ ui_over'),
    'ui_over': ('ui_over｜把字疊在畫面下方', '→ ui_switch'),
    'ui_switch': ('ui_switch｜沒字就跳過', '有字＝ui_over，沒字＝原畫面。→ ui_preview'),
    'out1': ('out1｜投影用（沒有字）', '→ /project1/live_fit → OUT → window。'),
    'ui_preview': ('ui_preview｜筆電用（有字）', '→ /project1/ui_sel → OUT_laptop。'),
}

N_M = {
    'in_raw': ('in_raw｜讀原始數字', '讀參數「原始資料 CHOP」＝/project1/osc_raw。\n只取 r_* s_* eng_* 頻道。→ newest'),
    'in_default': ('in_default｜沒資料時的預設值', '沒臉、照片靜止的數字。→ default_now'),
    'newest': ('newest｜只留最新一筆', 'Lag=0：一格內收到好幾筆只取最新。→ in_merge'),
    'default_now': ('default_now｜預設值變即時', 'Lag=0，讓固定值和即時資料時間對齊。'),
    'in_merge': ('in_merge｜真資料優先', '有真資料用真資料，沒有用預設值。→ raw'),
    'raw': ('raw｜整理好的原始數字', '後面全部從這裡拿。'),
    'sel_face': ('sel_face｜有沒有臉（0/1）', 'raw 的 r_face。→ face_gate、face_watch'),
    'base_ok': ('base_ok｜基準抓好了沒', '腳本 calib 控制：0＝等基準時肖像先不動。'),
    'base_ok_now': ('base_ok_now｜變即時', 'Lag=0。→ face_gate'),
    'face_gate': ('face_gate｜有臉 且 基準好了', 'r_face × base_ok。→ face_soft'),
    'face_soft': ('face_soft｜淡入淡出', '臉出現 0.25 秒淡入、消失 0.5 秒淡出。→ face'),
    'face': ('face｜沒臉回原畫的開關', '後面每條都 × face：沒臉時慢慢回到原照片。'),
    'face_watch': ('face_watch｜臉出現 / 消失時', '叫 calib：臉消失 >2 秒再出現 → 自動重抓基準。'),
    'tick': ('tick｜每秒一次', '1Hz 方波 → tick_exec。'),
    'tick_exec': ('tick_exec｜保險', '每秒檢查：漏掉「臉出現」就補叫。'),
    'sel_track': ('sel_track｜要記基準的頻道', '角度、位置、大小、眉、表情。→ base、delta'),
    'base': ('base｜基準快照（Hold）', '按 R / 臉回來 / 校正時記住「現在的姿勢」。\n低頭時按 → 之後麗莎一直抬頭。'),
    'base_now': ('base_now｜基準變即時', 'Lag=0，才能跟即時資料相減。'),
    'delta': ('delta｜現在 − 基準', '你正視時＝0，肖像也不動。→ 各分支'),
    'scale_now': ('scale_now｜現在頭大小', '→ scale_ratio'),
    'scale_base': ('scale_base｜基準頭大小', '→ scale_base_safe'),
    'scale_base_safe': ('scale_base_safe｜避免除以 0', '夾在 0.1~100。→ scale_ratio'),
    'scale_ratio': ('scale_ratio｜現在 ÷ 基準', '靠近 >1、遠離 <1。→ scale_gain'),
    'd_rot': ('d_rot｜三個角度差', 'pitch 點頭 / yaw 轉頭 / roll 歪頭。→ pitch_fix'),
    'brow_for_pitch': ('brow_for_pitch｜挑眉量', '改名成 r_pitch 好跟角度相加。'),
    'brow_up_only': ('brow_up_only｜只算往上挑', '負的切成 0。→ brow_k'),
    'brow_k': ('brow_k｜挑眉 × Browpitchk', 'Browpitchk 35：太小→挑眉時麗莎抬頭；\n太大→挑眉時反而低頭。'),
    'pitch_fix': ('pitch_fix｜修正後角度', '角度 ＋ 挑眉補償。→ rot_gain'),
    'rot_gainval': ('rot_gainval｜三個角度的倍數', 'Rotpitch / Rotyaw / Rotroll（都 1.0）。\nRotyaw 0→1.5＝轉頭從不轉到更誇張。'),
    'rot_gainval_now': ('rot_gainval_now｜變即時', 'Lag=0。→ rot_gain'),
    'rot_gain': ('rot_gain｜角度 × 倍數', '→ rot_limit'),
    'rot_limit': ('rot_limit｜最多 ±40°', '避免轉到崩壞。→ rot_noface'),
    'rot_noface': ('rot_noface｜沒臉回 0', '× face。→ rot_smooth'),
    'rot_smooth': ('rot_smooth｜頭部平滑', 'One Euro 濾波。Smoothrot 1.0：\n大＝穩但慢半拍，小＝跟得快但抖。'),
    'base_rot': ('base_rot｜基準角度', '→ rot_abs、base_c'),
    'rot_abs': ('rot_abs｜基準 ＋ 處理後差值', '變回絕對角度。→ rot_c'),
    'rot_c': ('rot_c｜改名 c_pitch c_yaw c_roll', '→ out_merge（送 AI）'),
    'base_c': ('base_c｜基準 c_bpitch…', '也送給 AI 參考。→ out_merge'),
    'd_move': ('d_move｜位置差（tx ty）', '→ move_gain'),
    'move_gain': ('move_gain｜× Moveamt（0.3）', '大＝頭在畫裡滑來滑去；0＝位置固定只轉。'),
    'move_dz_clip': ('move_dz_clip｜死區範圍', '±0.018 × Moveamt 以內算晃動。'),
    'move_dead': ('move_dead｜去掉小晃動', '原值 − 死區內的部分。→ move_noface'),
    'move_noface': ('move_noface｜沒臉回 0', '→ move_smooth'),
    'move_smooth': ('move_smooth｜位移平滑', '跟 Smoothrot 一起調。→ move_c'),
    'move_c': ('move_c｜改名 c_tx c_ty', '→ out_merge'),
    'scale_gain': ('scale_gain｜× Scalefollow（0）', '0＝鎖住大小。作者規定不能縮放彈跳 → 保持 0。'),
    'scale_limit': ('scale_limit｜最多 ±30%', '→ scale_noface'),
    'scale_noface': ('scale_noface｜沒臉回 0', '→ scale_smooth'),
    'scale_smooth': ('scale_smooth｜縮放平滑', '→ scale_plus1'),
    'scale_plus1': ('scale_plus1｜＋1', '變成倍率（1＝原大小）。→ scale_c'),
    'scale_c': ('scale_c｜改名 c_scale', '→ out_merge'),
    'g_brow': ('g_brow｜表情：眉（01,02）', '→ x_brow'),
    'x_brow': ('x_brow｜× Expbrow（1.0）', '0＝眉毛不動；大＝挑眉更明顯。'),
    'g_mouth_xz': ('g_mouth_xz｜表情：嘴角橫向', '嘴 06,12,14,17,19,20 的 x,z。→ x_mouth_xz'),
    'x_mouth_xz': ('x_mouth_xz｜× Lipkeepxz(0.7)×Expmouth', '大＝笑容明顯；小＝嘴角不太動。'),
    'g_mouth_y': ('g_mouth_y｜表情：嘴唇上下', '嘴的 y。→ x_mouth_y'),
    'x_mouth_y': ('x_mouth_y｜× Lipkeepy(0.3)×Expmouth', '大＝嘴型誇張但易變形；小＝張合靠 Mouthmax。'),
    'g_eye': ('g_eye｜表情：眼睛', '眼 11,13,15,16,18。→ x_eye'),
    'x_eye': ('x_eye｜× 0（關掉）', '眼睛交給 c_eye（眨眼）處理，這裡不用。'),
    'g_other': ('g_other｜表情：其他點', '→ x_other'),
    'x_other': ('x_other｜× 1', '照原樣。'),
    'exp_merge': ('exp_merge｜63 個表情合回來', '→ exp_noface'),
    'exp_noface': ('exp_noface｜沒臉回 0', '→ exp_smooth'),
    'exp_smooth': ('exp_smooth｜表情平滑', 'Smoothexp 1.0：大＝穩但慢，小＝快但抖。'),
    'exp_c': ('exp_c｜改名 c_e00x…', '→ out_merge'),
    'sel_mouth': ('sel_mouth｜張嘴原始值', 'r_mouth。→ mouth01'),
    'sel_eye': ('sel_eye｜左右眼', '→ eye_avg'),
    'eye_avg': ('eye_avg｜左右平均', '→ eye_name'),
    'eye_name': ('eye_name｜改名 blink01', '→ blink01'),
    'sel_brow': ('sel_brow｜眉高（相對基準）', '→ brow01'),
    'mouth01': ('mouth01｜張嘴換成 0~1', '閉嘴 Mouthclosed(0.001) → 0、張最大 Mouthmaxr(0.09) → 1。\nMouthmaxr 小＝稍張就全開。'),
    'blink01': ('blink01｜眨眼換成 0~1', 'Eyeopen 0.26：大＝容易誤眨；小＝要閉很緊。\n低頭/歪頭時自動放寬。'),
    'brow01': ('brow01｜挑眉換成 0~1', 'Browrest → 0、Browmax(0.09) → 1。'),
    'mouth_clamp': ('mouth_clamp｜夾 0~1', '→ feat_merge'),
    'blink_clamp': ('blink_clamp｜夾 0~1', '→ feat_merge'),
    'brow_clamp': ('brow_clamp｜夾 0~1', '→ feat_merge'),
    'feat_merge': ('feat_merge｜嘴、眼、眉合併', '→ feat_noface'),
    'feat_noface': ('feat_noface｜沒臉回 0', '→ feat_smooth'),
    'feat_smooth': ('feat_smooth｜平滑', 'Smoothexp。→ lipeye、norm_merge'),
    'photo': ('photo｜照片本來的嘴、眼', 's_lip、s_eye（AI 送來）。→ lipeye'),
    'lipeye_names': ('lipeye_names｜頻道名 c_lip c_eye', '→ lipeye_now'),
    'lipeye_now': ('lipeye_now｜變即時', 'Lag=0。→ lipeye'),
    'lipeye': ('lipeye｜算 c_lip、c_eye', 'c_lip＝照片嘴 ＋ 張嘴×(Mouthmax−照片嘴)。\nMouthmax 0.55：大(0.8)＝張很開露牙；小＝微張。'),
    'norm_rot': ('norm_rot｜角度（給 compose）', '→ norm_merge'),
    'norm_face': ('norm_face｜face（給 compose）', '→ norm_merge'),
    'norm_merge': ('norm_merge｜合併', '→ out_norm'),
    'out_norm': ('out_norm｜給 compose 的訊號', 'face、mouth01、blink01、brow01、角度。'),
    'out_merge': ('out_merge｜所有 c_* 合併', '角度、基準、位移、縮放、嘴眼、表情。→ out_c'),
    'out_c': ('out_c｜送給 AI 的控制值', '→ oscout'),
    'oscout': ('oscout｜送回 AI（OSC 7021）', '127.0.0.1:7021。參數「送出 OSC」關掉\n→ 麗莎停在原畫（AI 還在跑），可拿來對照。'),
    'calib': ('calib｜流程腳本（不是每格跑）', '重抓基準、臉出現/消失、8 秒校正、存讀 JSON。'),
    'par_exec': ('par_exec｜按鈕 → calib', 'Recenter、Calibstart、存/讀設定檔。'),
}

# 欄標題（不框住節點，只放在每一段最上面）
HEAD_M = [('in_raw', '① 輸入'), ('sel_track', '② 基準'), ('d_rot', '③ 挑眉補償 / 分組'), ('rot_gainval', '④ 增益'),
          ('rot_limit', '⑤ 限制'), ('rot_noface', '⑥ 沒臉回 0'), ('rot_smooth', '⑦ 平滑'), ('base_rot', '⑧ 輸出')]
HEAD_C = [('eng_fallback', '① 輸入'), ('eng_alpha', '② 遮罩'), ('comp_matte', '③ 合成'), ('post_blur', '④ 後製'),
          ('ui_text', '⑤ 狀態字'), ('out1', '⑥ 輸出')]

KEYCB_TEACH = r'''# 鍵盤（教學版只留真的用得到的 4 個鍵）
#   F＝投影視窗全螢幕　Esc＝關掉投影視窗　R＝重新抓基準（觀眾正視鏡頭時按）　C＝開始 8 秒校正
def onKey(dat, key, character, alt, lAlt, rAlt, ctrl, lCtrl, rCtrl, shift, lShift, rShift, state, time, cmd, lCmd, rCmd):
    if not state:
        return
    k = key.lower()
    if k == 'esc':
        op('window').par.winclose.pulse()
    elif k == 'f':
        op('window').par.winopen.pulse()
    elif k == 'r':
        op('engine').par.Recenter.pulse()
    elif k == 'c':
        op('motion').par.Calibstart.pulse()
'''

README = '''【資料流（由左到右）】
① 輸入：OBS 虛擬攝影機 → engine（AI 自己直接讀，預設 camobs）
   cam → cam_fit → spout_cam 只有攝影機來源選 td 才打開
② AI 引擎：AI 量到的數字 ─OSC 7020→ osc_raw；AI 畫好的臉 ─Spout→ spout_engine
③ 動作：osc_raw → motion（扣基準、放大、平滑）─OSC 7021→ 回 AI
④ 合成：spout_engine → compose（貼回原畫、去背、銳化）
⑤ 輸出：live_fit（等比放進 1280×800）→ OUT → window（投影）

【開機順序】
1. 建議先開 OBS、按「啟動虛擬攝影機」（晚開也可以：AI 讀不到或畫面卡住 8 秒會自己重接）
2. 開這個 toe，等 20–40 秒（AI 載入模型）
3. 點 engine：運行狀態＝運作中、AI FPS 5–9
4. 正視鏡頭按 R（重新抓基準），按 F 投影全螢幕、Esc 關

【常見問題】
• 麗莎不動：看 engine 運行狀態 / AI FPS（0＝AI 沒跑；1–3＝顯示卡被搶，關掉 Chrome 等）
• 一直歪頭或抬頭：基準抓歪了 → 正視鏡頭按 R
• 「最近報錯」不會自己清掉，可能是舊訊息
• 一次只開一份蒙娜麗莎 toe（兩份會搶 AI 和攝影機）
• 不要把 TD 的 cam 改去讀 OBS：會凍在第一格（所以預設由 AI 直接讀）

【10 個動手小實驗（改完記得改回）】
1. motion Rotyaw 1→0：轉頭時麗莎不轉；→1.5：轉得更誇張
2. motion Smoothrot 1→0.1：跟得快但會抖；→2：很穩但慢半拍
3. motion Mouthmax 0.55→0.8：嘴張很開、露牙；→0.3：只微張
4. motion Lipkeepxz 0.7→0：你笑時麗莎嘴角不動
5. motion Lipkeepy 0.3→0.8：嘴型更像你但容易變形
6. 頭歪一邊按 R 再回正：麗莎往反方向歪（基準的意思）
7. motion 連線頁 Outactive 關：麗莎停在原畫（AI 還在跑），可對照
8. compose Bgsep 關：頭轉時背景跟著扭；Feather 0：脖子出現硬線
9. compose Postsharp 0.5→2：更清楚但頭邊出現白邊顆粒
10. engine 攝影機來源→影片檔＋選測試影片：不用真人也能測

詳細補充：資料夾裡的 詳細補充_給講義網站.md
之後修改一律先「另存新檔」開副本再改。'''


# ---------------------------------------------------------------- 1. 刪掉沒用的 / 關掉用不到的
def _cleanup(P):
    co = P.op('compose')
    fade, lf = P.op('gallery_fade'), P.op('live_fit')
    if fade is not None and lf is not None and co is not None:
        lf.inputConnectors[0].connect(co.outputConnectors[0])
        _kill(P, 'gallery_fade', '換畫淡出淡入；LEAN 沒有畫廊 → 亮度永遠 1，多一層而已')
    _kill(P, 'readme', '舊說明 DAT → 改成 README 便利貼＋README_FIRST')
    _kill(P, 'keys_callbacks', 'keyboardin 自動產生的空白 callbacks，keys 用的是 keys_cb')
    _kill(P.op('engine'), 'readme', '舊說明 DAT → 改成每個節點的 note')
    _kill(P.op('engine'), 'status_in_callbacks', 'udpin 自動產生的空白 callbacks，status_in 用的是 status_cb')
    REMOVED.append('刪除 /project1、engine、motion、compose 裡所有舊的大框便利貼（改成一個節點一個 note）')
    for c in (P, P.op('engine'), P.op('motion'), co):
        if c is not None:
            _kill_notes(c)
    kc = P.op('keys_cb')
    if kc is not None:
        kc.text = KEYCB_TEACH
        REMOVED.append('改寫 /project1/keys_cb：拿掉 M/N/P/V 鍵（特效、畫廊、v11 在 LEAN 不存在）')
    for n in ('cam', 'spout_cam'):
        o = P.op(n)
        if o is not None and hasattr(o.par, 'active') and o.par.active.expr:
            REMOVED.append('關掉 /project1/%s（Active 綁 engine 攝影機來源，只有選 td 才開）' % n)
    if co is not None:
        ph, fs = co.op('post_hsv'), co.op('fx_switch')
        if ph is not None and fs is not None:
            for dst, idx in (('out1', 0), ('ui_over', 1), ('ui_switch', 0)):
                d = co.op(dst)
                if d is not None:
                    d.inputConnectors[idx].connect(ph)
            for g in ('fx_oil', 'fx_frame', 'fx_wake'):
                o = co.op(g)
                if o is not None:
                    for dk in list(o.docked):
                        dk.destroy()
                    _kill(co, g, '展場特效 GLSL；Fxmode 預設「無」沒用到')
                for suf in ('_pixel', '_info'):
                    _kill(co, g + suf, '特效的 GLSL 程式碼 DAT')
            _kill(co, 'fx_switch', '特效切換；特效拿掉後 out1 / ui_over / ui_switch 直接接 post_hsv')
            try:
                for p in co.customPages:
                    if p.name == '特效':
                        p.destroy()
                        REMOVED.append('刪除 compose 參數頁「特效」（Fxmode/Fxamount/Fxfaceprotect/Fxcenter，只給特效用）')
            except Exception as e:
                print('teach page', e)


# ---------------------------------------------------------------- 2. 格子排版 ＋ 每個節點一個 docked note
def _grid(comp, cells, notes, color, x0=0, ytop=0):
    """cells: {名稱: (欄, 列)}；note 固定在節點右邊、上緣對齊，dock 到節點。
    欄寬＝節點寬 + GAP + note 寬 + GAP；列高＝這一列最高的（節點或 note）+ GAP → 保證 40 px 間距"""
    ops = {n: comp.op(n) for n in cells if comp.op(n) is not None}
    cols = sorted(set(c for n, (c, r) in cells.items() if n in ops))
    rows = sorted(set(r for n, (c, r) in cells.items() if n in ops))
    notes = {n: (notes[n][0], _fill(ops[n], n, notes[n][1])) for n in ops if n in notes}
    nh = {n: _note_h(notes[n][1]) if n in notes else 0 for n in ops}
    colw = {c: max(max(ops[n].nodeWidth, NW) for n, (cc, r) in cells.items() if n in ops and cc == c) + GAP + 30
            for c in cols}
    rowh = {r: max(ops[n].nodeHeight + GAP + nh[n] for n, (c, rr) in cells.items() if n in ops and rr == r) + GAP + 20
            for r in rows}
    cx, x = {}, x0
    for c in cols:
        cx[c] = x
        x += colw[c]
    ry, y = {}, ytop
    for r in rows:
        ry[r] = y
        y -= rowh[r]
    for n, o in ops.items():
        c, r = cells[n]
        o.nodeX, o.nodeY = cx[c], ry[r] - o.nodeHeight
        if n in notes:
            t, b = notes[n]
            nx, ny = o.nodeX, o.nodeY - GAP - nh[n]          # note 固定在節點正下方（水平連線不會穿過 note）
            a = _ann(comp, 'n_' + n, t, b, nx, ny, NW, nh[n], color)
            try:
                a.dock = o
            except Exception as e:
                print('dock', n, e)
            a.nodeX, a.nodeY = nx, ny   # dock 後再設一次位置
    return cx, ry, x, y


def _orig_cells(comp, names):
    """用原本 build 的座標推回（欄, 列）順序：同一個 x＝同一欄、同一個 y＝同一列"""
    xs = sorted(set(comp.op(n).nodeX for n in names if comp.op(n) is not None))
    ys = sorted(set(-comp.op(n).nodeY for n in names if comp.op(n) is not None))
    return {n: (xs.index(comp.op(n).nodeX), ys.index(-comp.op(n).nodeY)) for n in names if comp.op(n) is not None}


def _heads(comp, heads, cx, cells, top, color):
    xmax = max(cx.values()) + NW
    for i, (anchor, label) in enumerate(heads):
        if anchor not in cells:
            continue
        c0 = cells[anchor][0]
        nxt = [cells[a][0] for a, l in heads[i + 1:] if a in cells]
        x0 = cx[c0]
        x1 = cx[nxt[0]] - GAP if nxt else xmax
        _ann(comp, 'h_%d' % i, label, '', x0, top + GAP, max(200, x1 - x0), 50, color, 0.95, FS)


def _layout_project(P):
    # 同一條線上的節點放同一列 → 連線都是水平的，不會穿過下方的 note
    cells = {'cam': (0, 0), 'cam_fit': (1, 0), 'spout_cam': (2, 0),
             'engine': (3, 1),
             'osc_raw': (4, 0), 'spout_engine': (4, 1),
             'motion': (5, 0),
             'compose': (6, 1),
             'live_fit': (7, 1), 'ui_sel': (7, 2), 'keys': (7, 3),
             'OUT': (8, 1), 'OUT_laptop': (8, 2), 'keys_cb': (8, 3),
             'window': (9, 1), 'start_exec': (9, 3)}
    rd = P.create(td.textDAT, 'README_FIRST')
    rd.text = README
    rd.comment = '先看我（文字版）'
    color = {'cam': 'in', 'cam_fit': 'in', 'spout_cam': 'in', 'engine': 'eng', 'osc_raw': 'eng', 'spout_engine': 'eng',
             'motion': 'mot', 'compose': 'com', 'live_fit': 'out', 'ui_sel': 'out', 'OUT': 'out', 'OUT_laptop': 'out',
             'window': 'out', 'keys': 'key', 'keys_cb': 'key', 'start_exec': 'key'}
    cx, ry, xend, yend = _grid(P, cells, N_P, COL['p'])
    for n, k in color.items():
        a = P.op('n_' + n)
        if a is not None:
            a.par.Backcolorr, a.par.Backcolorg, a.par.Backcolorb = COL[k]
    heads = [('cam', '① 輸入（攝影機來源選 td 才用）'), ('engine', '② AI 引擎（engine＋接收）'), ('motion', '③ 動作 motion'),
             ('compose', '④ 合成 compose'), ('live_fit', '⑤ 輸出 1280×800（＋鍵盤、開檔）')]
    _heads(P, heads, cx, cells, 0, COL['title'])
    _ann(P, 'title_banner', '蒙娜麗莎 LivePortrait 基底版（教學版）　由左往右：① 輸入 → ② AI 引擎 → ③ 動作 → ④ 合成 → ⑤ 輸出',
         '上排＝數字線（osc_raw → motion → OSC 回 AI）；下排＝畫面線（spout_engine → compose → OUT）。沒拉線的地方是網路封包。',
         0, GAP + 50 + GAP, xend, 90, COL['title'], 0.95, 13)
    # README：最左邊一張便利貼（不框節點）＋ README_FIRST 文字 DAT 在它下面
    rw = 560
    rtop = GAP + 50 + GAP + 90
    rh = _note_h(README, rw)
    rx = -(rw + 3 * GAP)
    _ann(P, 'README_note', 'README 先看我', README, rx, rtop - rh, rw, rh, COL['readme'], 0.95, FS)
    rd.nodeX, rd.nodeY = rx, rtop - rh - GAP - rd.nodeHeight
    t, b = N_P['README_FIRST']
    h = _note_h(b)
    a = _ann(P, 'n_README_FIRST', t, b, rx, rd.nodeY - GAP - h, NW, h, COL['readme'])
    try:
        a.dock = rd
    except Exception:
        pass
    a.nodeX, a.nodeY = rx, rd.nodeY - GAP - h
    comments = {'cam': 'td 模式才啟用', 'engine': '點我看狀態', 'osc_raw': 'OSC 7020', 'spout_engine': 'Spout LP_Engine',
                'motion': 'OSC 7021 回 AI', 'OUT': '投影（無字）', 'OUT_laptop': '筆電（有字）'}
    for n, c in comments.items():
        if P.op(n) is not None:
            P.op(n).comment = c


def _layout_engine(e):
    if e is None:
        return
    cells = {'core': (0, 0), 'parexec': (1, 0), 'exec': (2, 0), 'status_in': (0, 1), 'status_cb': (1, 1)}
    cx, ry, xend, yend = _grid(e, cells, N_E, COL['eng'])
    _ann(e, 'title_engine', 'engine 裡面：只負責「開關外部 AI」和「收狀態」',
         '數字 → /project1/osc_raw（OSC 7020）；畫面 → /project1/spout_engine（Spout）；動作回送 ← motion（OSC 7021）。',
         0, GAP, xend, 90, COL['title'], 0.95, 13)


def _layout_comp(c, notes, heads, color, title, body):
    names = [o.name for o in c.children if o.OPType != 'annotateCOMP']
    cells = _orig_cells(c, names)
    cx, ry, xend, yend = _grid(c, cells, notes, color)
    _heads(c, heads, cx, cells, 0, COL['title'])
    _ann(c, 'title_' + c.name, title, body, 0, GAP + 50 + GAP, xend, 90, COL['title'], 0.95, 13)
    miss = [n for n in names if n not in notes]
    if miss:
        print('[teach] 沒有 note 的節點', c.path, miss)
    return miss


# ---------------------------------------------------------------- 主程式
MISSING = []


def apply(P):
    del REMOVED[:]
    del MISSING[:]
    _cleanup(P)
    _layout_project(P)
    _layout_engine(P.op('engine'))
    mo, co = P.op('motion'), P.op('compose')
    if mo is not None:
        MISSING.extend(_layout_comp(mo, N_M, HEAD_M, COL['mot'],
                                    'motion 裡面：AI 原始數字 → 給 AI 的控制值（由左到右）',
                                    '從 in_raw（讀 /project1/osc_raw）開始，最右 oscout 送到 OSC 7021 給 AI；out_norm 給 compose。上排角度，往下：位移、縮放、63 個表情、嘴眼眉。'))
    if co is not None:
        MISSING.extend(_layout_comp(co, N_C, HEAD_C, COL['com'],
                                    'compose 裡面：AI 畫面 ＋ 原畫 → 去背合成 → 後製 → 輸出（由左到右）',
                                    'eng_in 讀 /project1/spout_engine；prep_* 讀 C:/td_envs/flp_tmp/lp_prep 的 4 張 PNG。最下面一列是大腦（logic 判斷、state 狀態）。'))
    rd = P.op('README_FIRST')
    if rd is not None:
        rd.text = README + '\n\n【教學版跟 v3 的差別】\n' + '\n'.join('• ' + r for r in REMOVED) + '\n'
    print('[teach] done;', len(REMOVED), 'changes; missing notes:', MISSING)
    return REMOVED
