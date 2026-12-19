# lp_nodes_build.py — LivePortrait 互動肖像 v2「節點版」主 build（Claude Code 2026-12-02）
# 用法：TD Textport（空白專案）執行  exec(open(r'<本檔路徑>', encoding='utf-8').read())
#       環境變數 LP_SAVE=1 → 蓋完存 LP_TOE（預設 Desktop/Touch Designer/LivePortrait互動肖像/LivePortrait互動肖像_v2_節點版.toe）
# 介面：C:/Users/21123/project7_switch/v8_nodes/INTERFACE_v8.md
#
# /project1 網路（左 → 右）：
#   ① 輸入   cam → cam_fit → spout_cam（Spout 'TD_Camera' 給 AI）
#   ② AI 引擎 engine（啟動/停止 lp_engine.py、照片、狀態）  osc_raw（AI 原始數值）  spout_engine（AI 畫面）
#   ③ 動作   motion（CHOP：平滑、增益、挑眉補償、校正 → OSC 回 AI）
#   ④ 合成   compose（TOP：去背合成、後製、特效、提示字）→ OUT → window
import os
import sys

TDH = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/td_digital_human'
LPDIR = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/LivePortrait互動肖像'
TOE = os.environ.get('LP_TOE', LPDIR + '/LivePortrait互動肖像_v2_節點版.toe')
PHOTO = os.environ.get('LP_PHOTO', 'C:/td_envs/flp_tmp/mona1024.jpg')
# 12/19 LP_LEAN=1：獨立蒙娜麗莎版＝只有 攝影機(OBS) → AI → motion → compose → 1280×800 → OUT
#   不建 畫廊換畫／特效(畫框)／破框待機片段／v11 狀態機（作者：不要畫框彈跳縮放）
# 12/19 LP_TEACH=1：教學版＝LEAN ＋ 排版整齊、每組節點旁白話 note、Camsource 預設 camobs、
#   關掉用不到的 TD cam 分支、刪掉 LEAN 殘留沒用的節點（後處理在 lp_nodes/teach_build.py）
TEACH = bool(os.environ.get('LP_TEACH'))
LEAN = bool(os.environ.get('LP_LEAN')) or TEACH
P = op('/project1')


def _set(o, **kw):
    for k, v in kw.items():
        if hasattr(o.par, k):
            try:
                setattr(o.par, k, v)
            except Exception as e:
                print('set', o.name, k, e)


def _note(parent, name, text, x, y, w=420, h=150, color=(0.25, 0.3, 0.38)):
    """便利貼（annotateCOMP）：繁中白話說明這一區在做什麼"""
    try:
        a = parent.create(annotateCOMP, name)
        a.nodeX, a.nodeY, a.nodeWidth, a.nodeHeight = x, y, w, h
        _set(a, Mode='annotate')
        for pn in ('Titletext', 'titletext'):
            if hasattr(a.par, pn):
                setattr(a.par, pn, text.split('\n')[0])
        for pn in ('Bodytext', 'bodytext'):
            if hasattr(a.par, pn):
                setattr(a.par, pn, '\n'.join(text.split('\n')[1:]))
        _set(a, Backcolorr=color[0], Backcolorg=color[1], Backcolorb=color[2], Bodyfontsize=11)
        a.tags.add('lp_note')
        return a
    except Exception as e:
        print('note', name, e)


# ---------------------------------------------------------------- engine COMP 內的腳本
CORE = r'''# core：啟動 / 停止 AI 引擎（lp_engine.py，跑在 FasterLivePortrait 的 Python 裡）
import os, socket, subprocess, time
PY = 'C:/FasterLivePortrait/venv/python.exe'
FLP = 'C:/FasterLivePortrait'
# 12/03：用 rgbfix 包裝啟動（修 FLP 臉部偵測紅藍對調，不改 FLP 資料夾）；參數與 lp_engine.py 相同
ENGINE = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/td_digital_human/tools/lp_engine_rgbfix.py'
LOG = 'C:/td_envs/flp_tmp/engine.log'
NOWIN = 0x08000000
PROCS = {}

def C():
    return parent()

def send(text):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(text.encode('utf-8'), ('127.0.0.1', 7010)); s.close()
    except Exception as e:
        C().par.Lasterror = 'UDP 送出失敗: %s' % e

def pid():
    return C().fetch('pid', 0)

def alive(p=None):
    p = p or pid()
    if not p:
        return False
    pr = PROCS.get(int(p))
    if pr is not None:
        return pr.poll() is None
    try:
        r = subprocess.run(['tasklist', '/FI', 'PID eq %d' % int(p), '/NH'], capture_output=True, text=True,
                           creationflags=NOWIN, timeout=5)
        return str(int(p)) in r.stdout
    except Exception:
        return False

def cam_arg():
    c = C(); m = c.par.Camsource.eval()
    if m == 'td':
        return 'td'
    if m == 'video':
        return c.par.Videofile.eval() or 'td'
    return m.replace('cam', '')

def start():
    c = C()
    if pid() and alive():
        return
    photo = c.par.Photo.eval() or 'C:/td_envs/flp_tmp/mona1024.jpg'
    cmd = [PY, ENGINE, '--src', photo, '--cam', cam_arg(), '--seg', str(int(c.par.Seg.eval()))]
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG):                              # [CW S6] 上一次的 log 留一份（當機原因才看得到）
            try:
                os.replace(LOG, LOG[:-4] + '_prev.log')
            except OSError:
                pass
        lf = open(LOG, 'w', encoding='utf-8'); lf.write('# ' + ' '.join(cmd) + '\n'); lf.flush()
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        p = subprocess.Popen(cmd, cwd=FLP, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             env=env, creationflags=NOWIN)
        lf.close()
    except Exception as e:
        c.par.Runstatus = '啟動失敗'; c.par.Lasterror = str(e)[:200]
        return
    PROCS[p.pid] = p
    c.store('pid', p.pid); c.store('t_start', time.time())
    c.par.Runstatus = '啟動中（約 20–40 秒）'

def stop(force=False):
    c = C(); p = pid()
    c.unstore('pid')
    c.par.Runstatus = '已停止'
    if not p:
        return
    send('quit')
    if force:
        time.sleep(0.3)
    run('args[0](args[1])', _kill_if_alive, p, delayMilliSeconds=10 if force else 3000, fromOP=c)

def _kill_if_alive(p):
    if alive(p):
        try:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(int(p))], capture_output=True, creationflags=NOWIN, timeout=5)
        except Exception:
            pass

def restart():
    stop(force=True)
    run('args[0]()', start, delayMilliSeconds=1500, fromOP=C())

def recenter():
    send('recenter')
    m = op('/project1/motion')
    if m is not None and hasattr(m.par, 'Recenter'):
        m.par.Recenter.pulse()

def watchdog():
    """每 2 秒：引擎意外結束 → 自動重啟。10 分鐘內前 3 次 3 秒後重開，之後每 60 秒試一次（不放棄、也不狂重開）[CW S6]"""
    c = C()
    if not c.par.Enable.eval():
        return
    p = pid()
    if p and alive(p):
        return
    if p:
        c.unstore('pid')
        hist = [t for t in c.fetch('restarts', []) if time.time() - t < 600] + [time.time()]
        c.store('restarts', hist)
        delay = 3 if len(hist) <= 3 else 60
        c.store('restart_at', time.time() + delay)
        c.par.Runstatus = 'AI 意外結束 → %d 秒後重啟（10 分鐘內第 %d 次）' % (delay, len(hist))
        run('args[0]()', start, delayMilliSeconds=delay * 1000, fromOP=c)
    elif time.time() > c.fetch('restart_at', 0):
        start()
'''

PAREXEC = r'''# 參數改了 → 對應動作
def onValueChange(par, prev):
    core = op('core').module
    n = par.name
    if n == 'Enable':
        core.start() if par.eval() else core.stop()
    elif n == 'Photo' and core.pid():
        core.send('reload ' + par.eval())
    elif n == 'Seg' and core.pid():
        core.send('seg %d' % int(par.eval()))
    elif n in ('Camsource', 'Videofile') and core.pid():
        core.restart()

def onPulse(par):
    core = op('core').module
    if par.name == 'Restart':
        core.restart()
    elif par.name == 'Recenter':
        core.recenter()
    elif par.name == 'Openlog':
        import os
        os.startfile(core.LOG.replace('/', chr(92)))
'''

EXEC = r'''# 開檔自動啟動 AI、關檔停止；每 2 秒看門狗
import os
def onStart():
    if parent().par.Enable.eval() and not os.environ.get('LP_NO_ENGINE'):
        run("op('core').module.start()", delayFrames=30, fromOP=me)
def onExit():
    op('core').module.stop(force=True)
def onFrameStart(frame):
    if frame % 120 == 0 and not os.environ.get('LP_NO_ENGINE'):
        op('core').module.watchdog()
'''

STATUS_CB = r'''# AI 引擎的文字狀態（UDP 7011）："status xxx" / "error xxx"
def onReceive(dat, rowIndex, message, bytes, peer):
    c = parent()
    kind, _, rest = message.strip().partition(' ')
    if kind == 'status':
        names = {'loading_models': '載入模型中', 'waiting_camera': '等待攝影機畫面', 'noface': '找不到臉',
                 'running': '運作中', 'waiting_photo': '等待照片', 'stopped': '已停止', 'error': '錯誤'}
        c.par.Runstatus = names.get(rest, rest)
    elif kind == 'error':
        if rest != 'none':
            c.par.Lasterror = rest[:200]
        co = op('/project1/compose')
        if co is not None and hasattr(co.par, 'Statusextra'):
            co.par.Statusextra = '' if rest == 'none' else rest[:60]
    return
'''


def build_engine(parent):
    e = parent.create(baseCOMP, 'engine')
    pg = e.appendCustomPage('AI引擎')
    pg.appendToggle('Enable', label='啟用 AI')[0].default = True
    e.par.Enable = True
    p = pg.appendFile('Photo', label='照片')[0]; p.default = PHOTO; e.par.Photo = PHOTO
    m = pg.appendMenu('Camsource', label='攝影機來源')[0]
    m.menuNames = ['td', 'camobs', 'cam0', 'cam1', 'video']
    m.menuLabels = ['TD 的 cam 節點（Spout）', 'OBS 虛擬攝影機（AI 直接讀，建議）', '電腦攝影機 0', '電腦攝影機 1', '影片檔（測試）']
    if LEAN:   # 12/19 獨立版/基底版：預設讓 AI 直接讀 OBS 虛擬攝影機（TD cam 讀 OBS vcam 會凍住）
        m.default = 'camobs'
        e.par.Camsource = 'camobs'
    pg.appendFile('Videofile', label='測試影片')
    pg.appendToggle('Seg', label='每格頭部分割')[0].default = True
    e.par.Seg = True
    pg.appendPulse('Recenter', label='重新定位人臉 (R)')
    pg.appendPulse('Restart', label='重啟 AI')
    pg.appendPulse('Openlog', label='打開 log')
    pg.appendStr('Runstatus', label='運行狀態')
    pg.appendStr('Lasterror', label='最近報錯')
    pg.appendFloat('Aifps', label='AI FPS')
    for n in ('Runstatus', 'Lasterror', 'Aifps'):
        e.par[n].readOnly = True
    e.par.Aifps.expr = "round(op('/project1/osc_raw')['eng_fps'].eval(), 1) if op('/project1/osc_raw') is not None and op('/project1/osc_raw')['eng_fps'] is not None else 0"

    core = e.create(textDAT, 'core'); core.text = CORE; core.nodeX, core.nodeY = 0, 200
    pe = e.create(parameterexecuteDAT, 'parexec'); pe.text = PAREXEC; pe.nodeX, pe.nodeY = 200, 200
    _set(pe, op=e.path, pars='*', valuechange=True, onpulse=True, custom=True, builtin=False)
    ex = e.create(executeDAT, 'exec'); ex.text = EXEC; ex.nodeX, ex.nodeY = 400, 200
    _set(ex, start=True, exit=True, framestart=True)
    cb = e.create(textDAT, 'status_cb'); cb.text = STATUS_CB; cb.nodeX, cb.nodeY = 600, 350
    ui = e.create(udpinDAT, 'status_in'); ui.nodeX, ui.nodeY = 600, 200
    _set(ui, port=7011, format='permessage', callbacks=cb.name, maxlines=20)
    rd = e.create(textDAT, 'readme'); rd.nodeX, rd.nodeY = 0, 0
    rd.text = ('engine：AI 引擎的開關\n'
               '這個 COMP 只負責「啟動 / 停止」外部的 Python 程式 lp_engine.py（LivePortrait AI）。\n'
               'AI 做三件事：找臉、量出頭的角度和表情（送到 osc_raw）、照 motion 傳回來的數字把照片變形（送到 spout_engine）。\n'
               '參數：照片、攝影機來源、重新定位、重啟、打開 log。出問題先看「運行狀態」「最近報錯」。\n')
    e.color = (0.55, 0.25, 0.25)
    return e


KEYCB = r'''# 鍵盤：Esc 關全螢幕、F 開全螢幕、R 重新定位、C 開始校正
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
    elif k == 'm':
        fx = op('fx_switcher')
        if fx is not None:
            names = list(fx.par.Mode.menuNames)
            fx.par.Mode = names[(names.index(fx.par.Mode.eval()) + 1) % len(names)]
    elif k in ('n', 'right'):
        if op('gallery') is not None:
            op('gallery').op('api').module.next()
    elif k in ('p', 'left'):
        if op('gallery') is not None:
            op('gallery').op('api').module.prev()
    elif k == 'v':
        s = op('sw_v11_master')
        if s is not None:
            s.par.index = 1 - int(s.par.index)
    elif k == 'c':
        m = op('motion')
        if m is not None and hasattr(m.par, 'Calibstart'):
            m.par.Calibstart.pulse()
'''

START = r'''# 開檔：自動開全螢幕視窗（無頭測試時不開）
import os
def onStart():
    if not os.environ.get('CRAYON_HEADLESS'):
        run("op('window').par.winopen.pulse()", delayFrames=60, fromOP=me)
'''


def _load_module(name):
    path = TDH + '/build/lp_nodes/' + name + '.py'
    if not os.path.exists(path):
        print('⚠ 缺少', path)
        return None
    g = dict(globals())
    g['__file__'] = path
    exec(compile(open(path, encoding='utf-8').read(), path, 'exec'), g)
    return g


def build():
    for o in list(P.children):
        if o.name in ('engine',):
            try:
                o.op('core').module.stop(force=True)
            except Exception:
                pass
        if o.name != '_bootstrap':
            o.destroy()

    # ① 輸入
    cam = P.create(videodeviceinTOP, 'cam'); cam.nodeX, cam.nodeY = -1400, 0
    try:
        dp = cam.par.device
        labels, names = list(dp.menuLabels), list(dp.menuNames)
        hit = [i for i, l in enumerate(labels) if 'obs' in l.lower()]
        if hit:
            dp.val = names[hit[0]]
    except Exception as e:
        print('camera menu', e)
    _set(cam, resolution='1280x720')
    cf = P.create(fitTOP, 'cam_fit'); cf.nodeX, cf.nodeY = -1200, 0
    cf.inputConnectors[0].connect(cam)
    _set(cf, outputresolution='custom', resolutionw=1280, resolutionh=720, fit='fitbest')
    sc = P.create(syphonspoutoutTOP, 'spout_cam'); sc.nodeX, sc.nodeY = -1000, 0
    sc.inputConnectors[0].connect(cf)
    _set(sc, sendername='TD_Camera')
    if LEAN:   # 12/19：camobs 模式用不到 TD 的 cam 分支 → 只有 engine 攝影機來源＝td 才啟用（不搶鏡頭）
        for o in (cam, sc):
            if hasattr(o.par, 'active'):
                o.par.active.expr = "op('/project1/engine').par.Camsource.eval() == 'td'"
    if LEAN:   # 12/19 基底版：AI 直接讀 OBS（engine 攝影機來源 camobs）→ 這一排平常關著
        _note(P, 'note_input', '① 輸入：攝影機（選 td 模式才用到）\n'
              '現在 engine 攝影機來源＝camobs：AI 自己讀 OBS 虛擬攝影機，cam / spout_cam 自動關閉。\n'
              '只有把 engine 攝影機來源改成「td」才會打開（TD 讀 OBS 常凍在第一格，所以不建議）。', -1420, 160, 560, 130)
    else:
        _note(P, 'note_input', '① 輸入：攝影機\n'
              'cam 選攝影機（預設 OBS Virtual Camera，要先在 OBS 按「啟動虛擬攝影機」）。\n'
              'spout_cam 把畫面用 Spout 分享給外面的 AI 程式（名字 TD_Camera）。', -1420, 160, 560, 130)

    # ② AI 引擎
    e = build_engine(P); e.nodeX, e.nodeY = -1000, -300
    oi = P.create(oscinCHOP, 'osc_raw'); oi.nodeX, oi.nodeY = -800, -300
    _set(oi, port=7020)
    si = P.create(syphonspoutinTOP, 'spout_engine'); si.nodeX, si.nodeY = -800, -550
    _set(si, sendername='LP_Engine')
    _note(P, 'note_engine', '② AI 引擎（LivePortrait）\n'
          'engine：開關外部 AI 程式（參數頁「AI引擎」換照片、重新定位、重啟）。\n'
          'osc_raw：AI 量到的「原始」頭部角度、嘴、眼、眉、63 個表情值（OSC 7020）。\n'
          'spout_engine：AI 變形好的肖像畫面（alpha = 頭部遮罩）。', -1020, -700, 560, 150)

    # ③ 動作（Agent A）
    g = _load_module('motion_build')
    mo = g['build'](P) if g else None
    if mo is not None:
        mo.nodeX, mo.nodeY = -500, -300
        try:
            mo.inputConnectors[0].connect(oi)
        except Exception:
            pass
    # ④ 合成（Agent B）
    g = _load_module('compose_build')
    co = g['build'](P) if g else None
    if co is not None:
        co.nodeX, co.nodeY = -200, -550
        try:
            co.inputConnectors[0].connect(si)
        except Exception:
            pass
    # ⑤ 畫廊＋待機（任務 G）：換畫淡出淡入、沒人時肖像自己呼吸眨眼
    g = _load_module('gallery_build') if not LEAN else None
    ga = g['build'](P) if g else None
    if ga is not None:
        ga.nodeX, ga.nodeY = -500, -50
    if ga is not None and mo is not None and mo.op('oscout') is not None:
        # 待機動畫「加」到 motion 送給 AI 的 c_*（idle_motion 已乘過 idle，互動時全 0）
        sel = mo.create(selectCHOP, 'idle_sel'); sel.nodeX, sel.nodeY = mo.op('out_c').nodeX, mo.op('out_c').nodeY - 150
        _set(sel, chops=ga.op('idle_motion').path, channames='c_pitch c_yaw c_roll c_eye')
        add = mo.create(mathCHOP, 'idle_add'); add.nodeX, add.nodeY = mo.op('oscout').nodeX, mo.op('oscout').nodeY - 150
        _set(add, chopop='add', match='name')
        add.inputConnectors[0].connect(mo.op('out_c'))
        add.inputConnectors[1].connect(sel)
        mo.op('oscout').inputConnectors[0].connect(add)
        add.comment = '待機動畫（gallery/idle_motion）加進要送給 AI 的控制值'
    # ⑥ 展場特效切換器（Gemini 第一輪 C 組，Claude 無頭實測修正版 extra/）：compose → fx_switcher → 淡入淡出
    fxs = None
    g = _load_module('extra/fx_switcher_build') if not LEAN else None
    if g is not None:
        # 12/03 瘦身：只建 fx_frame（其他 10 種特效約吃 220 MiB VRAM、CPU 12%）；名單和 bypass 用的 _names() 要一起改
        keep = ('none', 'fx_frame')
        g['FX_LIST'] = [x for x in g['FX_LIST'] if x[0] in keep]
        old = "['none','fx_brush','fx_frame','fx_awaken','fx_gold','fx_glow','fx_blink','fx_parallax','fx_fade','fx_pip','fx_trail','fx_grade']"
        g['SWITCH_CTRL'] = g['SWITCH_CTRL'].replace(old, repr(list(keep)))
    if g is not None and co is not None:
        try:
            # 只送 motion/out_norm（不要跟 gallery 的 LFO 待機頻道 Merge：兩個 live CHOP 速率不同 → sample 暴增卡死 TD）
            ch = P.create(selectCHOP, 'fx_chans'); ch.nodeX, ch.nodeY = -200, -800
            if mo is not None and mo.op('out_norm') is not None:
                _set(ch, chops=mo.op('out_norm').path)
            sc = P.create(selectTOP, 'fx_clean'); sc.nodeX, sc.nodeY = -200, -700
            _set(sc, top=co.path + '/prep_clean_bg')
            fxs = g['build'](P); fxs.nodeX, fxs.nodeY = 0, -550
            srcs = {'in1': co.outputConnectors[0], 'in2': sc, 'in3': P.op('cam_fit'), 'in_chop': ch}
            for conn in fxs.inputConnectors:
                src = srcs.get(conn.inOP.name)
                if src is not None:
                    conn.connect(src)
            fxs.par.Amount = 1.0
            fxs.par.Mode = 'fx_frame'      # 預設：古典畫框（agent 實測最推薦，0.25 ms）；M 鍵輪流換
        except Exception as ex:
            print('fx_switcher', ex)
            fxs = None
    # ⑦ 破框待機（extra3/popout）：肖像放進畫框＋上下黑邊；沒人（gallery idle）時頭探出畫框。
    #    popout 參數 Enable 關掉 → frame_switch 直接走原本全螢幕畫面
    pre = fxs.outputConnectors[0] if fxs is not None else (co.outputConnectors[0] if co is not None else None)
    # 12/03 瘦身：不建舊 popout（關著也吃約 260 MiB VRAM）；破框待機改由 v9 Blender 預渲染
    g = None
    po = None
    if g is not None and pre is not None:
        try:
            ps = P.create(nullTOP, 'pre_frame'); ps.nodeX, ps.nodeY = 100, -700
            ps.inputConnectors[0].connect(pre)
            po = g['build'](P); po.nodeX, po.nodeY = 100, -850
            # 肖像要跟頭部遮罩（spout_engine）同尺寸同比例才對得上 → 用 compose/out1，不用 fx_switcher 的輸出
            po.par.Portrait = (co.path + '/out1') if co is not None else ps.path
            if co is not None and co.op('state') is not None:
                po.par.Active.expr = "float(op('/project1/compose/state')['eng_ok'] or 0)"
            if co is not None:
                po.par.Cleanbg = co.path + '/prep_clean_bg'
            if ga is not None and ga.op('idle') is not None:
                po.par.Idlechop = ga.op('idle').path
            po.par.Enable = False   # 12/03 預設關：Pearl 等畫遮罩太淡不會探頭、Mona 脖子有接縫 → 修好再開
            fsw = P.create(switchTOP, 'frame_switch'); fsw.nodeX, fsw.nodeY = 150, -550
            fsw.inputConnectors[0].connect(ps)
            fsw.inputConnectors[1].connect(po.op('out1'))
            fsw.par.index.expr = "int(op('popout').par.Enable)"
            fsw.comment = '0＝原本全螢幕；1＝畫框＋破框待機（popout 的 Enable）'
            pre = fsw.outputConnectors[0]
        except Exception as ex:
            print('popout', ex)
    fade = P.create(levelTOP, 'gallery_fade'); fade.nodeX, fade.nodeY = 200, -550
    try:
        fade.inputConnectors[0].connect(pre)
    except Exception:
        pass
    if ga is not None:
        fade.par.brightness1.expr = "float(op('/project1/gallery/fade')['fade']) if op('/project1/gallery/fade') is not None and op('/project1/gallery/fade')['fade'] is not None else 1"
    fade.comment = '換畫時淡出淡入（亮度＝gallery/fade）'
    out = P.create(nullTOP, 'OUT'); out.nodeX, out.nodeY = 350, -550
    out.inputConnectors[0].connect(fade)
    # ⑧ v9 待機片段（Blender 預渲染的「孤獨／失控」破框片段＋作品七矩陣）：
    #    互動畫面先等比放進 1280×800（跟視窗看到的一樣：置中、左右黑邊）→ idle_clip → OUT
    #    片段檔：C:/td_envs/flp_tmp/popout_clips/<照片檔名>_lonely.mp4 / _unstable.mp4 / _unstable_mask.mp4；沒有片段的畫＝照舊
    g = _load_module('extra3/idle_clip_build') if not LEAN else None
    if LEAN:
        lf = P.create(fitTOP, 'live_fit'); lf.nodeX, lf.nodeY = 250, -700
        _set(lf, outputresolution='custom', resolutionw=1280, resolutionh=800, fit='fitbest')
        lf.inputConnectors[0].connect(fade)
        out.inputConnectors[0].connect(lf)
        out.comment = 'OUT＝肖像等比放進 1280×800（投影機原生解析度）'
    if g is not None:
        try:
            lf = P.create(fitTOP, 'live_fit'); lf.nodeX, lf.nodeY = 250, -700
            _set(lf, outputresolution='custom', resolutionw=1280, resolutionh=800, fit='fitbest')   # fitbest＝等比放進去、留黑邊（沒有 fitinside 這個選項）
            lf.inputConnectors[0].connect(fade)
            ic = g['build'](P); ic.nodeX, ic.nodeY = 300, -850
            ic.par.Live = lf.path
            if ga is not None and ga.op('idle') is not None:
                ic.par.Idlechop = ga.op('idle').path
            if mo is not None and mo.op('out_norm') is not None:
                ic.par.Facechop = mo.op('out_norm').path
            # 畫名＝引擎目前照片的檔名（去掉資料夾和副檔名），例：mona1024
            ic.par.Name.expr = "op('/project1/engine').par.Photo.eval().replace(chr(92), '/').split('/')[-1].rsplit('.', 1)[0]"
            # COMP 裡面的節點不能直接拉線到外面（存檔後線會不見）→ 用 Select TOP 取 idle_clip/out1
            isel = P.create(selectTOP, 'idle_out'); isel.nodeX, isel.nodeY = 300, -700
            _set(isel, top=ic.op('out1').path)
            out.inputConnectors[0].connect(isel)
            out.comment = 'OUT＝idle_clip/out1（1280×800）：互動時＝畫面本身，待機時＝Blender 破框片段'
        except Exception as ex:
            print('idle_clip', ex)
            out.inputConnectors[0].connect(fade)

    # ⑨ v11 A2（12/04）：虛擬畫框 429×640＋待機/互動/預兆/失控/空畫/走回 狀態機（extra3/mona_v11_a2_build.py）
    #    sw_v11_master：0＝舊版（上面的 OUT 來源，保底）、1＝mona_v11。V 鍵切換。舊版時 v11 狀態機不跑。
    g11 = _load_module('extra3/mona_v11_a2_build') if not LEAN else None
    if g11 is not None:
        try:
            g11['build_v11_a2']()
            m11 = P.op('mona_v11'); m11.nodeX, m11.nodeY = 750, -850
            old_src = out.inputs[0] if out.inputs else fade
            swm = P.create(switchTOP, 'sw_v11_master'); swm.nodeX, swm.nodeY = 350, -450
            old_src.outputConnectors[0].connect(swm.inputConnectors[0])
            s11 = P.create(selectTOP, 'v11_out'); s11.nodeX, s11.nodeY = 150, -450
            _set(s11, top=m11.op('OUT_FINAL').path)
            s11.outputConnectors[0].connect(swm.inputConnectors[1])
            swm.par.index = 0
            out.inputConnectors[0].connect(swm)
            m11.op('state_machine_exec').par.active.expr = "int(op('/project1/sw_v11_master').par.index) == 1"
            swm.comment = 'V 鍵切換：0＝舊版（v8＋Blender 破框片段）、1＝v11 A2 虛擬畫框＋狀態機'
        except Exception as ex:
            print('mona_v11', ex)

    # 筆電操作用：OUT ＋ compose 的狀態字/警告（投影的 OUT 不含字）
    if co is not None and co.op('ui_preview') is not None:
        ui = P.create(selectTOP, 'ui_sel'); ui.nodeX, ui.nodeY = 350, -700
        _set(ui, top=co.op('ui_preview').path)
        lap = P.create(nullTOP, 'OUT_laptop'); lap.nodeX, lap.nodeY = 550, -700
        lap.inputConnectors[0].connect(ui)
        lap.viewer = True
        lap.comment = '筆電看這個：有狀態字/攝影機警告；投影機只輸出 OUT（沒有字）'
    w = P.create(windowCOMP, 'window'); w.nodeX, w.nodeY = 550, -550
    _set(w, winop=out.path, borders=False, justifyh='center', justifyv='center', cursorvisible='hide')
    try:
        # [CW M7] 全螢幕開在投影機：有 1280×800 的螢幕就用它，否則用「不是主螢幕」的那台，只有筆電時才用筆電
        pick = ("next((i for i, m in enumerate(monitors) if (m.width, m.height) == (1280, 800)), "
                "next((i for i, m in enumerate(monitors) if not m.isPrimary), 0))")
        _set(w, justifyoffsetto='specifydisplay', winoffsetx=0, winoffsety=0, size='fill')
        w.par.display.expr = pick
        w.par.winw.expr = 'monitors[int(me.par.display)].width'
        w.par.winh.expr = 'monitors[int(me.par.display)].height'
    except Exception as ex:
        print('window', ex)
    kc = P.create(textDAT, 'keys_cb'); kc.text = KEYCB; kc.nodeX, kc.nodeY = 300, -300
    k = P.create(keyboardinDAT, 'keys'); k.nodeX, k.nodeY = 100, -300
    _set(k, callbacks=kc.name)
    se = P.create(executeDAT, 'start_exec'); se.text = START; se.nodeX, se.nodeY = 500, -300
    _set(se, start=True)
    rd = P.create(textDAT, 'readme'); rd.nodeX, rd.nodeY = 100, -100
    rd.text = ('LivePortrait 互動肖像 v2（節點版）\n'
               '1. 開 OBS → 按「啟動虛擬攝影機」，再開這個檔；AI 約 20–40 秒後開始動。\n'
               '2. 鍵盤：F 全螢幕、Esc 關全螢幕、R 重新定位人臉、C 開始校正、N/P（或左右鍵）換畫、M 換特效。\n'
               '3. 流程：cam → AI（engine）→ osc_raw 原始數值 → motion 處理 → 回 AI 變形 → spout_engine → compose 合成 → OUT。\n'
               '4. 換照片：engine 參數「照片」。調動作：motion 參數頁。調畫面/特效：compose 參數頁。\n'
               '5. 出問題：engine 的「運行狀態」「最近報錯」，log 在 C:/td_envs/flp_tmp/engine.log\n')
    if LEAN:
        _note(P, 'note_out', '④ 輸出\nlive_fit 等比放進 1280×800 → OUT → window 全螢幕（F 開、Esc 關）。\nkeys：R 重新定位、C 校正。OUT_laptop＝筆電看（有狀態字）。', 80, -720, 420, 120)
    else:
        _note(P, 'note_out', '④ 輸出\nOUT → window 全螢幕（F 開、Esc 關）。keys：R 重新定位、C 校正、N/P 換畫。\ngallery_fade：換畫時淡出淡入。', 80, -720, 420, 120)
    if TEACH:
        gt = _load_module('teach_build')
        if gt is not None:
            gt['apply'](P)
    return e, mo, co


LP = build()
print('LivePortrait v2 nodes built:', [x.path if x is not None else None for x in LP])
# TDMCP：讓 Claude 能直接看/調正在跑的 TD（localhost:13316）。放在 / 根目錄，不在 /project1 裡
_TDMCP = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/TDMCP.tox'
try:
    if os.path.exists(_TDMCP) and op('/TDMCP') is None and not os.environ.get('LP_NO_TDMCP'):
        _m = op('/').loadTox(_TDMCP)
        _m.name = 'TDMCP'
        _m.nodeX, _m.nodeY = 400, 0
except Exception as _e:
    print('TDMCP load failed', _e)
if os.environ.get('LP_SAVE'):
    os.makedirs(os.path.dirname(TOE), exist_ok=True)
    for f in (TOE, TOE[:-4] + '.1.toe'):
        if os.path.exists(f):
            os.remove(f)
    _b = P.op('_bootstrap')          # 無頭測試的開機腳本不能存進正式檔
    if _b is not None:
        _b.destroy()
    project.save(TOE)
    print('saved', TOE)
