# -*- coding: utf-8 -*-
# =====================================================================
# stage1_flp_option.py — 階段 1 加開關：「紙偶版 / AI 版（FasterLivePortrait）」
#
# 用法：在 TD 裡開 dh_full_v3_obs.toe → 新增一個 Text DAT → 把這個檔案的內容貼進去
#       → 右鍵 Run Script（或在 Textport 打 op('這個DAT').run()）。可以重複跑，不會疊兩份。
#
# 做了什麼：
#   head_done（紙偶版）──────────────┐
#                                    ├─► portrait_switch ─► portrait_out（後面的階段照常接）
#   flp_grab（抓 FLP 的 Render 視窗）─► flp_fit ─┘
#
#   stage1_face 多一個參數 Facemode（Control 頁）：0 = 紙偶版，1 = AI 版
#   AI 版要先在 TD 外面啟動 FasterLivePortrait（tools/flp_launcher.bat），它會開一個叫 Render 的視窗。
#   Render 視窗不能縮小（縮小就抓不到），可以被別的視窗蓋住沒關係（⚠ 待實測）。
# =====================================================================

STAGE = '/project1/stage1_face'
WINDOW_TITLE = 'Render'          # FasterLivePortrait 即時模式的視窗名字（run.py 裡 cv2.imshow('Render', ...)）


def log(level, msg):
    print('[stage1_flp] %-4s %s' % (level, msg))


def make(parent_op, optype, name, x, y, comment=''):
    o = parent_op.op(name)
    if o is None:
        o = parent_op.create(optype, name)
    o.nodeX, o.nodeY = x, y
    if comment:
        o.comment = comment
    return o


def pick_window(grab):
    """在 Screen Grab TOP 的 Source 選單裡找 Render 視窗；找到就選它。"""
    try:
        grab.par.refreshsource.pulse()
    except Exception:
        pass
    names = list(grab.par.source.menuNames)
    for n in names:
        if n == WINDOW_TITLE:
            grab.par.source = n
            return True
    return False


st = op(STAGE)
if st is None:
    log('ERR', '找不到 %s：請先跑 build_all.py 或開 dh_full_v3_obs.toe' % STAGE)
else:
    hd = st.op('head_done')
    po = st.op('portrait_out')

    # ---- 1. 開關參數 Facemode ----
    if st.par['Facemode'] is None:
        page = [p for p in st.customPages if p.name == 'Control']
        page = page[0] if page else st.appendCustomPage('Control')
        p = page.appendMenu('Facemode', label='臉的做法')[0]
        p.menuNames = ['puppet', 'ai']
        p.menuLabels = ['紙偶版（TD 裡面）', 'AI 版（FasterLivePortrait）']
        p.default = 'puppet'

    # ---- 2. 抓 FasterLivePortrait 的視窗 ----
    grab = make(st, screengrabTOP, 'flp_grab', 1400, -600, 'AI 版：抓 FasterLivePortrait 的 Render 視窗')
    fit = make(st, fitTOP, 'flp_fit', 1600, -600, '縮放成跟紙偶版一樣大')
    fit.inputConnectors[0].connect(grab)
    fit.par.outputresolution = 'custom'
    fit.par.resolutionw = po.width if po.width > 128 else 640
    fit.par.resolutionh = po.height if po.height > 128 else 954
    fit.par.fit = 'fitbest'

    # ---- 3. 開關：紙偶版 / AI 版 ----
    sw = make(st, switchTOP, 'portrait_switch', 1800, -300, '0 = 紙偶版、1 = AI 版（看 Facemode 參數）')
    sw.inputConnectors[0].connect(hd)
    sw.inputConnectors[1].connect(fit)
    sw.par.index.expr = "1 if parent().par.Facemode.eval() == 'ai' else 0"
    po.nodeX = 2000
    po.inputConnectors[0].connect(sw)

    # 只在 AI 版時才抓畫面（不用的時候不浪費效能）
    grab.par.active.expr = "parent().par.Facemode.eval() == 'ai'"

    found = pick_window(grab)
    if found:
        log('OK', '找到 FasterLivePortrait 的 Render 視窗')
    else:
        log('TODO', '還沒看到 Render 視窗：先啟動 FasterLivePortrait，再到 flp_grab 的 Source 按 Refresh 選 Render，'
                    '或重跑這個腳本')
    log('OK', '完成：stage1_face 的 Facemode 參數切到「AI 版」就會換成 FasterLivePortrait 的畫面')
