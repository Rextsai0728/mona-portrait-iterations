# gallery_build.py — v8 節點版 LivePortrait：gallery COMP（任務 G：畫廊換畫 ＋ 展場待機）［Claude 網頁版審查修正 12-03，標 [CW]］
# 用法（在 TD 裡）：mod = 匯入此檔；g = mod.build(op('/project1')) → 回傳 /project1/gallery
# 做的事：
#   1. 畫廊：掃 Folder 裡的 jpg/png，Next/Prev（或沒人 Autosec 秒）就換畫＝改 op('/project1/engine').par.Photo，
#      換畫前後淡出淡入 → 輸出 gallery/fade（CHOP，1＝畫面全亮、0＝全黑），compose 讀它乘上畫面。
#   2. 待機：osc_raw 的 r_face 連續 0 超過 Idlesec 秒 → 待機；有臉連續 Wakesec 秒 → 回互動。
#      待機時產生「呼吸 / 輕微轉頭 / 眨眼」→ 輸出 gallery/idle_motion（c_pitch c_yaw c_roll c_eye 差值 + idle 0..1）。
#   3. 鍵盤：gallery.op('api').module.next() / prev()
# 效能：動畫全部是 CHOP（LFO / Noise / Math / Cross）。Python 只在「事件」時跑：臉出現/消失、每秒 1 次 tick、按按鈕、換畫那幾秒。
try:
    from td import *  # noqa: F401,F403
except Exception:
    pass
import td

GX, GY = 200, 150
BG = {'gal': (0.20, 0.30, 0.45), 'idle': (0.25, 0.40, 0.30), 'live': (0.42, 0.35, 0.20), 'out': (0.22, 0.42, 0.22)}
MONA = 'C:/td_envs/flp_tmp/mona1024.jpg'
FOLDER = 'C:/td_envs/flp_tmp/gallery/'

# ---------------------------------------------------------------- api（textDAT，當 Python 模組用）
API = r'''# gallery 的流程控制（不是每格跑；只在事件時跑）
#   next() / prev()    換下一張 / 上一張（鍵盤、按鈕、自動換畫都呼叫這裡）
#   face_on/face_off   r_face 0↔1 時由 face_exec 呼叫 → 決定「待機 / 互動」
#   tick()             每秒 1 次：每 10 秒重掃資料夾、沒人太久就自動換畫
#   init()             開檔 / build 完呼叫一次
import os, shutil
EXTS = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff')
MONA = 'C:/td_envs/flp_tmp/mona1024.jpg'


def G():
    return me.parent()


def now():
    return absTime.seconds


# ---------- 小工具 ----------
def _face_chop():
    return op(G().par.Facechop.eval())


def _chan(o, name, default=None):
    if o is None:
        return default
    c = o.chan(name)
    return float(c.eval()) if c is not None else default


def has_face():
    return (_chan(_face_chop(), 'r_face', 0.0) or 0.0) > 0.5


def _engine():
    return op(G().par.Engine.eval())


def _photo_ver():
    return _chan(_face_chop(), 'eng_photo_ver', None)


def _photo_fail():
    # [CW] 引擎新頻道：照片載入失敗次數（舊引擎沒有 → None，退回比對 Lasterror 字串）
    return _chan(_face_chop(), 'eng_photo_fail', None)


def _engine_running():
    e = _engine()
    return e is None or bool(e.fetch('pid', 0, storeDefault=False))   # 找不到 engine COMP 時當作在跑（照舊等）


def _set_status():
    g = G()
    imgs = images()
    idle = g.op('state').par.value0.eval() > 0.5
    mode = '待機中（肖像自己動）' if idle else '互動中'
    if g.fetch('swapping', 0, storeDefault=False):
        mode += ' · 換畫中'
    n = len(imgs)
    s = '%s · 第 %d / %d 張' % (mode, g.par.Index.eval() + 1, n) if n else mode + ' · 資料夾沒有圖片'
    if g.par.Status.eval() != s:
        g.par.Status.val = s


# ---------- 資料夾 ----------
def ensure_folder():
    """資料夾不存在就建立；裡面沒有圖就放 mona1024.jpg 當第一張"""
    f = G().par.Folder.eval()
    if not f:
        return
    try:
        os.makedirs(f, exist_ok=True)
        has_img = any(x.lower().endswith(EXTS) for x in os.listdir(f))
        if not has_img and os.path.isfile(MONA):
            shutil.copy(MONA, os.path.join(f, os.path.basename(MONA)))
            rescan()
    except Exception as e:
        debug('gallery folder', e)


def rescan():
    G().op('files').par.refreshpulse.pulse()


def images():
    t = G().op('files')
    if t is None or t.numRows < 2:
        return []
    col = t.col('path')
    out = [c.val.replace(chr(92), '/') for c in (col[1:] if col else [])]
    return sorted(p for p in out if p.lower().endswith(EXTS))


def _cur_index(imgs):
    e = _engine()
    if e is not None and hasattr(e.par, 'Photo'):
        cur = str(e.par.Photo.eval()).replace(chr(92), '/').lower()
        for i, p in enumerate(imgs):
            if p.lower() == cur:
                return i
    return min(G().par.Index.eval(), max(len(imgs) - 1, 0))


# ---------- 換畫（淡出 → 改 Photo → 等引擎讀好 → 淡入） ----------
def next():
    go(+1)


def prev():
    go(-1)


def go(step):
    g = G()
    imgs = images()
    if len(imgs) <= 1:          # 只有一張（或沒有）→ 不用換，也不要白白淡出（Gemini 審查 G8）
        _set_status()
        return
    if g.fetch('swapping', 0, storeDefault=False):
        return                                 # 換畫中再按就忽略（展場防連按）
    bad = g.fetch('bad_photos', [], storeDefault=False) or []
    cur, i = _cur_index(imgs), None
    for k in range(1, len(imgs) + 1):            # 跳過引擎讀不出臉的照片
        c = (cur + step * k) % len(imgs)
        if imgs[c].lower() not in bad:
            i = c
            break
    if i is None:
        _set_status()
        return
    g.par.Index.val = i
    g.store('swapping', 1)
    g.store('last_change_t', now())
    tok = g.fetch('swap_tok', 0, storeDefault=False) + 1
    g.store('swap_tok', tok)
    g.op('fade_target').par.value0 = 0         # 開始淡出
    _set_status()
    run('args[0](args[1], args[2])', _swap, imgs[i], tok,
        delayMilliSeconds=int(g.par.Fadesec.eval() * 1000 * 1.2) + 50, fromOP=me)


def _swap(path, tok):
    g = G()
    if g.fetch('swap_tok', 0, storeDefault=False) != tok:
        return
    g.store('ver0', _photo_ver())
    g.store('fail0', _photo_fail())
    g.store('swap_t', now())
    g.store('swap_path', path)
    e = _engine()
    g.store('err0', str(e.par.Lasterror.eval()) if e is not None and hasattr(e.par, 'Lasterror') else '')
    if e is not None and hasattr(e.par, 'Photo'):
        e.par.Photo.val = path                 # 引擎看到 Photo 變了會自己 reload（1–5 秒）
    else:
        debug('gallery: 找不到引擎', g.par.Engine.eval())
    run('args[0](args[1])', _wait, tok, delayMilliSeconds=200, fromOP=me)


def _wait(tok):
    """換畫後每 0.2 秒看一次：引擎的 eng_photo_ver 變了（照片讀好了）或等太久 → 淡入"""
    g = G()
    if g.fetch('swap_tok', 0, storeDefault=False) != tok:
        return
    v0 = g.fetch('ver0', None, storeDefault=False)
    v = _photo_ver()
    el = now() - g.fetch('swap_t', 0, storeDefault=False)
    # [CW] 引擎沒在跑（Enable 關掉 / 重啟中）→ Photo 改了也不會 reload，不要黑畫面等 Maxwait（25 秒）
    ready = (v is not None and (v0 is None or v != v0)) or el >= g.par.Maxwait.eval() or (el > 1.0 and not _engine_running())
    f, f0 = _photo_fail(), g.fetch('fail0', None, storeDefault=False)
    if f is not None and f0 is not None:
        # [CW] 用引擎的失敗計數判斷（不會被其他錯誤字蓋掉；同一張連續失敗也看得出來）
        failed = f != f0
        code = int(round(_chan(_face_chop(), 'eng_photo_err', 0.0) or 0))
    else:
        # 舊引擎：比對 Lasterror 字串（原本的做法）
        e = _engine()
        err = str(e.par.Lasterror.eval()) if e is not None and hasattr(e.par, 'Lasterror') else ''
        failed = err != g.fetch('err0', '', storeDefault=False) and any(
            k in err for k in ('no face in photo', 'photo load failed', 'photo not found'))
        code = 2 if 'photo load failed' in err else 1
    if failed:
        # 引擎讀不出這張（已自動救援過）→ 引擎還在用舊照片 → 淡入舊照片後跳下一張
        sp = str(g.fetch('swap_path', '', storeDefault=False)).lower()
        bad = list(g.fetch('bad_photos', [], storeDefault=False) or [])
        if code in (1, 3) and sp and sp not in bad:
            # [CW] 只有「照片裡沒臉」「檔案不見」才永久跳過；code 2（讀檔/前處理出錯，例如 GPU 記憶體暫時不夠）只跳過這一次
            bad.append(sp)
            g.store('bad_photos', bad)
        streak = g.fetch('fail_streak', 0, storeDefault=False) + 1
        g.store('fail_streak', streak)
        debug('gallery: 這張讀不出來（原因 %d），跳下一張：' % code, sp)
        g.store('swap_reason', 'bad')
        run('args[0](args[1])', _fadein, tok, delayMilliSeconds=300, fromOP=me)
        # [CW] 連續失敗次數 ≥ 圖片數 → 停止自動跳（原本 code 2 不記壞照片時可能一直閃）
        if len(bad) < len(images()) and streak < len(images()):
            run('args[0](1)', go, delayMilliSeconds=int(g.par.Fadesec.eval() * 1000) + 800, fromOP=me)
        return
    if not ready:
        run('args[0](args[1])', _wait, tok, delayMilliSeconds=200, fromOP=me)
        return
    if v is not None and v0 is not None and v != v0:
        g.store('fail_streak', 0)
    g.store('swap_reason', 'ver' if (v is not None and v0 is not None and v != v0) else 'timeout')
    run('args[0](args[1])', _fadein, tok, delayMilliSeconds=300, fromOP=me)   # 多等 0.3 秒讓 compose 也讀好


def _fadein(tok):
    g = G()
    if g.fetch('swap_tok', 0, storeDefault=False) != tok:
        return
    g.op('fade_target').par.value0 = 1
    g.store('swapping', 0)
    _set_status()


# ---------- 待機 / 互動 ----------
def set_idle(v):
    g = G()
    v = 1 if (v or g.par.Forceidle.eval()) else 0
    if g.op('state').par.value0.eval() != v:
        g.op('state').par.value0 = v
        g.store('idle_t', now())
    _set_status()


def face_on():
    g = G()
    g.store('face_seen', 1)
    tok = g.fetch('face_tok', 0, storeDefault=False) + 1
    g.store('face_tok', tok)
    run('args[0](args[1])', _check_wake, tok, delayMilliSeconds=int(g.par.Wakesec.eval() * 1000), fromOP=me)


def face_off():
    g = G()
    g.store('face_seen', 0)
    tok = g.fetch('face_tok', 0, storeDefault=False) + 1
    g.store('face_tok', tok)
    g.store('face_off_t', now())
    run('args[0](args[1])', _check_idle, tok, delayMilliSeconds=int(g.par.Idlesec.eval() * 1000), fromOP=me)


def _check_wake(tok):
    # 這段時間臉一直都在（中間閃一下沒臉 → face_tok 會變 → 取消）
    if G().fetch('face_tok', 0, storeDefault=False) == tok and has_face():
        set_idle(0)


def _check_idle(tok):
    if G().fetch('face_tok', 0, storeDefault=False) == tok and not has_face():
        set_idle(1)


# ---------- 每秒 1 次 ----------
def tick():
    g = G()
    t = now()
    hf = 1 if has_face() else 0                    # chopexec 會漏掉「頻道一出現就是 1」→ 每秒補對一次
    if hf != g.fetch('face_seen', -1, storeDefault=False):
        (face_on if hf else face_off)()
    if t - g.fetch('scan_t', -1e9, storeDefault=False) >= 10.0:     # 每 10 秒重掃資料夾
        g.store('scan_t', t)
        rescan()
    # [CW] 引擎一直卡在「等照片」(eng_state 5)：例如開機時 Photo 是壞照片 / 檔案被刪 → 引擎沒有照片可以跑。
    #      原本只有換畫時才會發現；現在 15 秒後自動換下一張。
    if _chan(_face_chop(), 'eng_state', -1) == 5 and not g.fetch('swapping', 0, storeDefault=False):
        s5 = g.fetch('st5_t', None, storeDefault=False)
        if s5 is None:
            g.store('st5_t', t)
        elif t - s5 > 15 and len(images()) > 1:
            g.unstore('st5_t')
            next()
    elif g.fetch('st5_t', None, storeDefault=False) is not None:
        g.unstore('st5_t')
    if g.par.Autochange.eval() and not has_face() and not g.fetch('swapping', 0, storeDefault=False):
        since = max(g.fetch('face_off_t', t, storeDefault=False), g.fetch('last_change_t', 0, storeDefault=False))
        if t - since >= g.par.Autosec.eval() and len(images()) > 1:
            next()
    _set_status()


def init():
    g = G()
    g.store('swapping', 0)
    g.store('last_change_t', now())
    g.op('fade_target').par.value0 = 1
    ensure_folder()
    rescan()
    if has_face():
        set_idle(0)
    else:
        face_off()        # 一開始就沒人 → Idlesec 秒後進待機
    _set_status()
'''

PAREXEC = r'''# 按鈕 / 參數改變 → 交給 api
def onPulse(par):
    a = op('api').module
    if par.name == 'Next':
        a.next()
    elif par.name == 'Prev':
        a.prev()
    elif par.name == 'Rescan':
        parent().store('bad_photos', [])
        parent().store('fail_streak', 0)
        a.ensure_folder(); a.rescan()


def onValueChange(par, prev):
    a = op('api').module
    if par.name == 'Folder':
        a.ensure_folder(); a.rescan()
    elif par.name == 'Forceidle':
        a.set_idle(par.eval() or (not a.has_face() and op('state').par.value0.eval() > 0.5))
'''

FACEEXEC = r'''# r_face 從 0→1 或 1→0 時才跑（不是每格）
def onOffToOn(channel, sampleIndex, val, prev):
    op('api').module.face_on()


def onOnToOff(channel, sampleIndex, val, prev):
    op('api').module.face_off()
'''

TICKEXEC = r'''# 每秒 1 次（tick 是 1Hz 方波）
def onOffToOn(channel, sampleIndex, val, prev):
    op('api').module.tick()
'''

STARTEXEC = r'''# 開檔時初始化（建立資料夾、決定一開始是不是待機）
def onStart():
    run("op('api').module.init()", delayFrames=30, fromOP=me)
'''

# (名字, 第幾欄起, 到第幾欄, 第幾列起, 到第幾列, 顏色, 標題, 內容)
NOTES = [
    ('note_gallery', 0, 5, 0, 0, 'gal', '① 畫廊：換畫 + 淡出淡入',
     'files 掃 Folder 裡的 jpg/png（資料夾有變就更新，另外每 10 秒保險重掃一次）。\n'
     '按 Next/Prev（或鍵盤）→ fade 先變黑 → 換 engine 的 Photo → 等 AI 讀好新照片 → 再淡入。\n'
     'fade：1＝畫面全亮、0＝全黑，compose 把畫面乘上它。Autochange：沒人超過 Autosec 秒自動換下一張。'),
    ('note_idle', 0, 4, 1, 1, 'idle', '② 待機偵測：有沒有人？',
     'face_in 只拿 osc_raw 的 r_face（1＝看到臉）。\n'
     '沒臉連續 Idlesec 秒（預設 5）→ state=1 待機；有臉連續 Wakesec 秒（預設 0.25）→ state=0 互動。\n'
     'idle 是 state 慢慢變化後的 0..1（Idleblend 秒），用來交叉淡化，不會突然跳。'),
    ('note_live', 0, 5, 2, 2, 'live', '③ 待機時肖像「自己活著」',
     'breath：很慢的正弦波 → 微微點頭（呼吸感）。sway_yaw / sway_roll：平滑雜訊 → 輕微左右轉、歪頭。\n'
     'blink：鋸齒波 → 每隔 Blinkperiod 秒眨一次眼（c_eye 變負＝眼睛閉一下）。\n'
     'cross：idle=0 時輸出全 0、idle=1 時輸出這些動畫 → idle_motion（直接「加」到 motion 的 c_* 就好）。'),
]


def _sp(o, name, v):
    try:
        setattr(o.par, name, v)
    except Exception:
        pass


def _expr(o, name, e):
    try:
        p = getattr(o.par, name)
        p.expr = e
        p.mode = td.ParMode.EXPRESSION
    except Exception as ex:
        print('gallery expr', o.name, name, ex)


def _pars(G):
    pg = G.appendCustomPage('畫廊')
    p = pg.appendFolder('Folder', label='圖片資料夾')[0]; p.default = FOLDER; p.val = FOLDER
    pg.appendPulse('Next', label='下一張 ▶')
    pg.appendPulse('Prev', label='◀ 上一張')
    pg.appendPulse('Rescan', label='重新掃描資料夾')
    p = pg.appendToggle('Autochange', label='沒人時自動換畫')[0]; p.default = True; p.val = True
    p = pg.appendFloat('Autosec', label='自動換畫秒數')[0]; p.default = 90; p.val = 90; p.normMin, p.normMax = 10, 600
    p = pg.appendFloat('Fadesec', label='淡出淡入秒數')[0]; p.default = 0.6; p.val = 0.6; p.normMin, p.normMax = 0.1, 3
    p = pg.appendFloat('Maxwait', label='最多等引擎幾秒')[0]; p.default = 25; p.val = 25; p.normMin, p.normMax = 1, 40
    p = pg.appendStr('Engine', label='引擎 COMP')[0]; p.default = '/project1/engine'; p.val = p.default
    p = pg.appendInt('Index', label='目前第幾張(0起)')[0]; p.default = 0
    p = pg.appendStr('Status', label='狀態')[0]; p.readOnly = True

    pg = G.appendCustomPage('待機')
    p = pg.appendStr('Facechop', label='臉部數值 CHOP')[0]; p.default = '/project1/osc_raw'; p.val = p.default
    p = pg.appendFloat('Idlesec', label='沒臉幾秒進待機')[0]; p.default = 5; p.val = 5; p.normMin, p.normMax = 1, 30
    p = pg.appendFloat('Wakesec', label='有臉幾秒回互動')[0]; p.default = 0.25; p.val = 0.25; p.normMin, p.normMax = 0, 5
    p = pg.appendFloat('Idleblend', label='切換淡化秒數')[0]; p.default = 1.5; p.val = 1.5; p.normMin, p.normMax = 0.1, 5
    p = pg.appendToggle('Forceidle', label='強制待機(測試用)')[0]; p.default = False
    p = pg.appendFloat('Breathamp', label='呼吸點頭(度)')[0]; p.default = 1.2; p.val = 1.2; p.normMin, p.normMax = 0, 5
    p = pg.appendFloat('Breathperiod', label='呼吸週期(秒)')[0]; p.default = 4.5; p.val = 4.5; p.normMin, p.normMax = 2, 10
    p = pg.appendFloat('Swayamp', label='轉頭幅度(度)')[0]; p.default = 2.5; p.val = 2.5; p.normMin, p.normMax = 0, 8
    p = pg.appendFloat('Swayperiod', label='轉頭快慢(秒)')[0]; p.default = 6; p.val = 6; p.normMin, p.normMax = 2, 20
    p = pg.appendFloat('Blinkdepth', label='眨眼深度')[0]; p.default = 0.28; p.val = 0.28; p.normMin, p.normMax = 0, 0.4
    p = pg.appendFloat('Blinkperiod', label='眨眼間隔(秒)')[0]; p.default = 4.5; p.val = 4.5; p.normMin, p.normMax = 2, 12


def _notes(G):
    for (n, c0, c1, r0, r1, col, title, body) in NOTES:
        try:
            a = G.create(td.annotateCOMP, n)
            a.nodeX, a.nodeY = int(c0 * GX) - 40, int(-r1 * GY) - 50
            a.nodeWidth = int((c1 - c0 + 1) * GX) - 10
            a.nodeHeight = int((r1 - r0) * GY) + 220
            _sp(a, 'Mode', 'annotate')
            _sp(a, 'Titletext', title)
            _sp(a, 'Bodytext', body)
            for pn, v in zip(('Backcolorr', 'Backcolorg', 'Backcolorb'), BG[col]):
                _sp(a, pn, v)
            _sp(a, 'Backcoloralpha', 0.35)
            _sp(a, 'Bodyfontsize', 11)
            a.tags.add('lp_note')
        except Exception as e:
            print('gallery note', n, e)


def build(parent, name='gallery'):
    old = parent.op(name)
    if old is not None:
        old.destroy()
    G = parent.create(td.baseCOMP, name)
    G.color = (0.30, 0.35, 0.55)
    G.comment = 'v8 gallery：換畫(fade) + 待機(idle_motion)'
    _pars(G)

    def mk(t, n, col, row, **kw):
        o = G.create(getattr(td, t), n)
        o.nodeX, o.nodeY = int(col * GX), int(-row * GY - 40)
        for k, v in kw.items():
            _sp(o, k, v)
        return o

    # ---- 程式 DAT（放最上面一排，跟節點分開）
    api = mk('textDAT', 'api', 0, -1.3); api.text = API
    pe = mk('parameterexecuteDAT', 'par_exec', 1, -1.3); pe.text = PAREXEC
    _sp(pe, 'op', G.path); _sp(pe, 'pars', 'Next Prev Rescan Folder Forceidle')
    _sp(pe, 'valuechange', True); _sp(pe, 'onpulse', True)
    se = mk('executeDAT', 'start_exec', 2, -1.3); se.text = STARTEXEC; _sp(se, 'start', True)

    # ---- ① 畫廊（第 0 列）
    f = mk('folderDAT', 'files', 0, 0, allextensions=False, imageextensions=False, extensions='jpg jpeg png webp bmp tif tiff',
           refresh=True, type='files')
    _expr(f, 'rootfolder', "parent().par.Folder")
    tk = mk('lfoCHOP', 'tick', 1, 0, wavetype='square', frequency=1, amp=0.5, offset=0.5, timeslice=True,
            channelname='tick')
    tx = mk('chopexecuteDAT', 'tick_exec', 2, 0); tx.text = TICKEXEC
    _sp(tx, 'chop', tk.name); _sp(tx, 'offtoon', True); _sp(tx, 'ontooff', False); _sp(tx, 'valuechange', False)
    ft = mk('constantCHOP', 'fade_target', 3, 0); ft.par.const0name = 'fade'; ft.par.const0value = 1
    fl = mk('lagCHOP', 'fade_lag', 4, 0, lagunit='seconds')
    # Lag 是「越接近越慢」的曲線；lag＝Fadesec/2 → 大約 Fadesec 秒就到 ~95%
    _expr(fl, 'lag1', "parent().par.Fadesec * 0.5"); _expr(fl, 'lag2', "parent().par.Fadesec * 0.5")
    fl.inputConnectors[0].connect(ft)
    fo = mk('nullCHOP', 'fade', 5, 0); fo.inputConnectors[0].connect(fl); fo.color = BG['out']

    # ---- ② 待機偵測（第 1 列）
    fi = mk('selectCHOP', 'face_in', 0, 1, channames='r_face')
    _expr(fi, 'chops', "parent().par.Facechop")
    fx = mk('chopexecuteDAT', 'face_exec', 1, 1); fx.text = FACEEXEC
    _sp(fx, 'chop', fi.name); _sp(fx, 'offtoon', True); _sp(fx, 'ontooff', True); _sp(fx, 'valuechange', False)
    st = mk('constantCHOP', 'state', 2, 1); st.par.const0name = 'idle'; st.par.const0value = 0
    il = mk('lagCHOP', 'idle_lag', 3, 1, lagunit='seconds')
    _expr(il, 'lag1', "parent().par.Idleblend"); _expr(il, 'lag2', "parent().par.Idleblend")
    il.inputConnectors[0].connect(st)
    io = mk('nullCHOP', 'idle', 4, 1); io.inputConnectors[0].connect(il)

    # ---- ③ 自己活著（第 2 列）
    br = mk('lfoCHOP', 'breath', 0, 2, wavetype='sin', timeslice=True, channelname='c_pitch')
    _expr(br, 'frequency', "1 / max(parent().par.Breathperiod, 0.1)")
    _expr(br, 'amp', "parent().par.Breathamp")
    sy = mk('noiseCHOP', 'sway_yaw', 0, 2.6, type='hermite', timeslice=True, channelname='c_yaw', seed=3,
            periodunit='seconds')
    _expr(sy, 'period', "parent().par.Swayperiod"); _expr(sy, 'amp', "parent().par.Swayamp")
    sr = mk('noiseCHOP', 'sway_roll', 0, 3.2, type='hermite', timeslice=True, channelname='c_roll', seed=7,
            periodunit='seconds')
    _expr(sr, 'period', "parent().par.Swayperiod * 1.3"); _expr(sr, 'amp', "parent().par.Swayamp * 0.5")
    # 眨眼：鋸齒波 0→1，只取最後 3%（約 0.13 秒）當「閉眼」→ 夾在 0..1 → Lag 讓睜眼慢一點（0.15 秒）→ × −Blinkdepth
    bl = mk('lfoCHOP', 'blink_ramp', 1, 3.8, wavetype='ramp', timeslice=True, channelname='c_eye')
    _expr(bl, 'frequency', "1 / max(parent().par.Blinkperiod, 0.5)")
    bs = mk('mathCHOP', 'blink_shape', 2, 3.8, preoff=-0.97, gain=1 / 0.03)
    bs.inputConnectors[0].connect(bl)
    bc = mk('limitCHOP', 'blink_clamp', 3, 3.8, type='clamp', min=0, max=1)
    bc.inputConnectors[0].connect(bs)
    bg = mk('lagCHOP', 'blink_open', 4, 3.8, lagunit='seconds', lag1=0, lag2=0.15)
    bg.inputConnectors[0].connect(bc)
    bd = mk('mathCHOP', 'blink_eye', 5, 3.8)
    _expr(bd, 'gain', "-parent().par.Blinkdepth")
    bd.inputConnectors[0].connect(bg)
    mg = mk('mergeCHOP', 'live_merge', 2, 2)
    for o in (br, sy, sr, bd):
        mg.inputConnectors[len(mg.inputs)].connect(o)
    zr = mk('constantCHOP', 'zero', 2, 1.5)
    for i, n in enumerate(['c_pitch', 'c_yaw', 'c_roll', 'c_eye']):
        setattr(zr.par, 'const%dname' % i, n); setattr(zr.par, 'const%dvalue' % i, 0)
    cr = mk('crossCHOP', 'cross', 3, 2)
    cr.inputConnectors[0].connect(zr); cr.inputConnectors[1].connect(mg)
    _expr(cr, 'cross', "op('idle')['idle']")
    om = mk('mergeCHOP', 'out_merge', 4, 2)
    om.inputConnectors[0].connect(cr); om.inputConnectors[1].connect(io)
    out = mk('nullCHOP', 'idle_motion', 5, 2); out.inputConnectors[0].connect(om); out.color = BG['out']

    _notes(G)
    # api 是模組：等 2 格讓 folderDAT 掃好再 init
    td.run("op(args[0]).op('api').module.init()", G.path, delayFrames=2)
    return G
