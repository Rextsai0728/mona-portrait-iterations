# lp_standalone_build.py — 獨立的「LivePortrait 互動肖像」專案（跟作品七分開）
# 用法：TD Textport（空白專案）執行  exec(open(r'<本檔路徑>', encoding='utf-8').read())
#       環境變數 LP_SAVE=1 → 蓋完存到 LP_TOE（預設 Desktop/Touch Designer/LivePortrait互動肖像/LivePortrait互動肖像_v1.toe）
# 網路（/project1）：
#   cam（Video Device In，預設找 OBS Virtual Camera）─┐
#   photo（照片，預設蒙娜麗莎）─────────────────────┴→ flp_portrait（Enable 預設開，開檔自動啟動 bridge）
#   → status_text（載入中/找不到臉…提示）疊上去 → OUT → window（開檔自動全螢幕；Esc 關、F 開）
import os

TDH = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/td_digital_human'
LPDIR = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/LivePortrait互動肖像'
TOE = os.environ.get('LP_TOE', LPDIR + '/LivePortrait互動肖像_v1.toe')
PHOTO = os.environ.get('LP_PHOTO', 'C:/td_envs/flp_tmp/mona1024.jpg')
P = op('/project1')


def _set(o, **kw):
    for k, v in kw.items():
        if hasattr(o.par, k):
            try:
                setattr(o.par, k, v)
            except Exception as e:
                print('set', o.name, k, e)


# 狀態文字（白話）：status_text 的 Text 參數用這個
UI = r'''# ui：畫面提示文字
import time
CAM_MSG = '攝影機沒畫面：請開 OBS → 按「啟動虛擬攝影機」（或點 cam 節點換攝影機）'

def cam_check():
    """每秒一次：攝影機畫面完全不動（OBS 虛擬攝影機沒啟動時是固定的 OBS 圖）或沒解析度 → 記成沒畫面"""
    import numpy as np
    cam = op('cam'); th = op('cam_thumb')
    bad = cam.width < 16
    try:
        a = th.numpyArray()[..., :3].astype('float32')
        prev = me.fetch('cam_prev', None)
        if prev is not None and prev.shape == a.shape:
            still = float(np.abs(a - prev).max()) < 0.004
            n = me.fetch('cam_still_n', 0) + 1 if still else 0
            me.store('cam_still_n', n)
            bad = bad or n >= 4 or float(a.max()) < 0.02   # 4 秒完全不動 或 全黑
        me.store('cam_prev', a)
    except Exception:
        pass
    me.store('cam_bad', bool(bad))

def label():
    c = op('flp_portrait')
    st = str(c.par.Runstatus.eval())
    k = st.split(' ')[0]
    if not c.par.Enable.eval():
        return '已暫停：flp_portrait 參數「啟用」打開就會開始'
    usecam = c.par.Camsource.eval() == 'td' and '--video' not in c.par.Bridgecmd.eval()
    if usecam and me.fetch('cam_bad', False) and k in ('running', 'noface', 'waiting_camera'):
        return CAM_MSG
    if k in ('running',):
        fps = str(c.par.Aifps.eval()) if hasattr(c.par, 'Aifps') else ''
    ps = str(c.par.Curpreset.eval()) if hasattr(c.par, 'Curpreset') else 'v7'
    gd = str(c.par.Guardstatus.eval()) if hasattr(c.par, 'Guardstatus') else 'ok'
    if fps:
        return f"風格:{ps} | AI:{fps} FPS | 防護:{gd}"
    return ''
    if k == 'noface':
        return '找不到臉：請正對鏡頭、臉亮一點（用 OBS 的話要先「啟動虛擬攝影機」）'
    if k in ('啟動中', 'starting'):
        return 'AI 啟動中…（第一次約 20–40 秒）'
    if k == 'loading_models':
        return 'AI 模型載入中…（約 20–40 秒）'
    if k == 'loading_photo':
        return '照片載入中…'
    if k in ('waiting_camera',):
        return '等待攝影機畫面…（檢查 cam 節點選對攝影機）'
    if k == 'waiting_photo':
        return '等待照片…'
    if k == 'error' or k == '啟動失敗':
        return '出錯了：' + str(c.par.Lasterror.eval())[:60]
    if k.startswith('已結束'):
        return 'AI 停止了：看 C:/td_envs/flp_tmp/bridge.log'
    if k == '已停止':
        return 'AI 準備啟動…'
    return 'AI 狀態：' + st[:40]
'''

KEYCB = r'''# Esc 關全螢幕視窗、F 開全螢幕、R 重新定位人臉
def onKey(dat, key, character, alt, lAlt, rAlt, ctrl, lCtrl, rCtrl, shift, lShift, rShift, state, time, cmd, lCmd, rCmd):
    if not state:
        return
    k = key.lower()
    if k == 'esc':
        op('window').par.winclose.pulse()
    elif k == 'f':
        op('window').par.winopen.pulse()
    elif k == 'r':
        op('flp_portrait').par.Recalibrate.pulse()
    elif key in ('1', 'num1') and hasattr(op('flp_portrait').par, 'Presetstyle'):
        op('flp_portrait').par.Presetstyle = 'v7'
    elif key in ('2', 'num2') and hasattr(op('flp_portrait').par, 'Presetstyle'):
        op('flp_portrait').par.Presetstyle = 'v10_rec'
    elif key in ('3', 'num3') and hasattr(op('flp_portrait').par, 'Presetstyle'):
        op('flp_portrait').par.Presetstyle = 'official_v9'
'''

START = r'''# 開檔：自動開全螢幕視窗（無頭測試時不開）；每秒檢查攝影機有沒有畫面
import os
def onFrameStart(frame):
    if frame % 60 == 0:
        op('ui').module.cam_check()
def onStart():
    if not os.environ.get('CRAYON_HEADLESS'):
        run("op('window').par.winopen.pulse()", delayFrames=60)
'''


def build():
    for n in ('cam', 'cam_thumb', 'photo', 'flp_portrait', 'status_text', 'status_bg', 'over', 'OUT', 'window',
              'ui', 'keys', 'keys_cb', 'start_exec', 'readme'):
        o = P.op(n)
        if o is not None:
            if n == 'flp_portrait':
                try:
                    o.op('core').module.stop(o, force=True)
                except Exception:
                    pass
            o.destroy()

    # ---- 攝影機 ----
    cam = P.create(videodeviceinTOP, 'cam'); cam.nodeX, cam.nodeY = -600, -200
    try:
        dp = cam.par.device
        labels = list(dp.menuLabels); names = list(dp.menuNames)
        hit = [i for i, l in enumerate(labels) if 'obs' in l.lower()]
        if hit:
            dp.val = names[hit[0]]
        print('camera devices:', labels, '-> chosen', dp.eval())
    except Exception as e:
        print('camera menu', e)
    _set(cam, resolution='1280x720')
    ct = P.create(resolutionTOP, 'cam_thumb'); ct.nodeX, ct.nodeY = -600, -350
    ct.inputConnectors[0].connect(cam)
    ct.par.outputresolution = 'custom'; ct.par.resolutionw = 32; ct.par.resolutionh = 18
    ct.viewer = False

    # ---- 照片 ----
    ph = P.create(moviefileinTOP, 'photo'); ph.nodeX, ph.nodeY = -600, 100
    ph.par.file = PHOTO

    # ---- flp_portrait（同一份 build，Enable 存成開的）----
    os.environ['FLP_PARENT'] = P.path
    os.environ['FLP_TOX'] = LPDIR + '/flp_portrait.tox'
    os.environ['FLP_ENABLE'] = '1'
    g = dict(globals()); g['__file__'] = TDH + '/build/flp_portrait_build.py'
    exec(open(TDH + '/build/flp_portrait_build.py', encoding='utf-8').read(), g)
    os.environ.pop('FLP_ENABLE', None)
    fp = P.op('flp_portrait'); fp.nodeX, fp.nodeY = -300, 0
    fp.inputConnectors[0].connect(ph)
    fp.inputConnectors[1].connect(cam)

    # ---- 狀態提示（載入中不黑畫面：COMP 內會先顯示照片，這裡再疊字）----
    u = P.create(textDAT, 'ui'); u.text = UI; u.nodeX, u.nodeY = -300, 300
    tx = P.create(textTOP, 'status_text'); tx.nodeX, tx.nodeY = -100, -200
    tx.par.text.expr = "op('ui').module.label()"
    _set(tx, outputresolution='custom', resolutionw=1280, resolutionh=120, fontsizex=44,
         alignx='center', aligny='center', bgcolorr=0, bgcolorg=0, bgcolorb=0, bgalpha=0.55,
         fontcolorr=1, fontcolorg=1, fontcolorb=1, fontalpha=1)
    try:
        tx.par.font = 'Microsoft JhengHei'
    except Exception:
        pass
    _set(tx, alpha=1)
    # 沒字時整條隱藏
    lv = P.create(levelTOP, 'status_bg'); lv.nodeX, lv.nodeY = 100, -200
    lv.inputConnectors[0].connect(tx)
    lv.par.opacity.expr = "1 if op('ui').module.label() else 0"

    ov = P.create(overTOP, 'over'); ov.nodeX, ov.nodeY = 300, 0
    ov.inputConnectors[0].connect(lv)       # 上層：提示字（底部）
    ov.inputConnectors[1].connect(fp.outputConnectors[0])       # 底層：肖像
    _set(ov, prefit='fithorz', justifyv='bottom', justifyh='center', fixedlayer='input2')
    ov.par.outputresolution = 'custom'
    ov.par.resolutionw.expr = "max(16, op('flp_portrait/out1').width)"
    ov.par.resolutionh.expr = "max(16, op('flp_portrait/out1').height)"
    out = P.create(nullTOP, 'OUT'); out.nodeX, out.nodeY = 500, 0
    out.inputConnectors[0].connect(ov)

    # ---- 全螢幕視窗 ----
    w = P.create(windowCOMP, 'window'); w.nodeX, w.nodeY = 700, 0
    _set(w, winop=out.path, borders=False, justifyh='center', justifyv='center',
         alwaysontop=False, cursorvisible='hide')
    try:
        w.par.winw.expr = 'monitors.primary.width'
        w.par.winh.expr = 'monitors.primary.height'
        w.par.winoffsetx = 0; w.par.winoffsety = 0
        _set(w, size='fill')
    except Exception as e:
        print('window size', e)

    kc = P.create(textDAT, 'keys_cb'); kc.text = KEYCB; kc.nodeX, kc.nodeY = 700, 300
    k = P.create(keyboardinDAT, 'keys'); k.nodeX, k.nodeY = 500, 300
    _set(k, callbacks=kc)
    try:
        k.par.callbacks = kc.name
    except Exception:
        pass
    se = P.create(executeDAT, 'start_exec'); se.text = START; se.nodeX, se.nodeY = 900, 300
    _set(se, start=True, framestart=True)

    rd = P.create(textDAT, 'readme'); rd.nodeX, rd.nodeY = -600, 400
    rd.text = ('LivePortrait 互動肖像 v1\n'
               '1. 開檔會自動啟動 AI（約 20-40 秒，畫面先顯示照片＋「載入中」）\n'
               '2. 攝影機：點 cam 節點 → Device 選你的攝影機（預設 OBS Virtual Camera）\n'
               '3. 換照片：點 photo 節點 → File 換成人像照（正臉、清楚）\n'
               '4. 鍵盤：Esc 關全螢幕、F 開全螢幕、R 重新定位人臉\n'
               '5. 調整：點 flp_portrait → 參數頁 精修 / 校正\n'
               '6. 出問題：看 flp_portrait 的「運行狀態」「最近報錯」與 C:/td_envs/flp_tmp/bridge.log\n')
    return fp


LP_COMP = build()
print('LivePortrait standalone built:', LP_COMP.path)
if os.environ.get('LP_SAVE'):
    os.makedirs(os.path.dirname(TOE), exist_ok=True)
    for f in (TOE, TOE[:-4] + '.1.toe'):   # 已存在時 TD 可能跳對話框 → 先刪（這是 build 產物）
        if os.path.exists(f):
            os.remove(f)
    project.save(TOE)
    print('saved', TOE)
