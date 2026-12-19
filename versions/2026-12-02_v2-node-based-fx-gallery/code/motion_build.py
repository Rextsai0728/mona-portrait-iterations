# motion_build.py — v8 節點版 LivePortrait：motion COMP（Agent A）［Claude 網頁版審查修正 12-03，標 [CW]］
# 用法（在 TD 裡）：mod = 匯入此檔；mod.build(op('/project1')) → 回傳 /project1/motion
# 做的事：把 AI 引擎送來的原始臉部數字（osc_raw 的 r_*）→ 基準差值、挑眉補償、增益、限制、沒臉回 0、平滑
#        → 用 OSC 送回引擎（c_* 頻道，127.0.0.1:7021），並輸出 out_norm（給 compose 特效用）。
# 數值處理全部是 CHOP 節點；只有「流程控制」（重抓基準、校正 4 步、存讀 JSON）用 DAT 腳本，而且不是每格跑。
# 外部依賴：只讀 Rawchop 參數指的 CHOP（預設 /project1/osc_raw）；不存在時只有黃色警告，不會壞、輸出＝照片靜止。
try:
    from td import *  # noqa: F401,F403
except Exception:
    pass
import td

GX, GY = 200, 150          # 節點格子間距
BG = {  # 區塊底色
    'in': (0.20, 0.30, 0.45), 'base': (0.25, 0.40, 0.30), 'brow': (0.45, 0.35, 0.20), 'gain': (0.40, 0.25, 0.40),
    'limit': (0.45, 0.22, 0.22), 'gate': (0.30, 0.30, 0.30), 'smooth': (0.20, 0.38, 0.40), 'out': (0.22, 0.42, 0.22),
    'calib': (0.42, 0.40, 0.18),
}

# 表情 21 點分組（FLP keypoint 編號）
G_BROW = [1, 2]
G_MOUTH = [6, 12, 14, 17, 19, 20]
G_EYE = [11, 13, 15, 16, 18]
G_OTHER = [i for i in range(21) if i not in G_BROW + G_MOUTH + G_EYE]
EXP_NAMES = ['r_e%02d%s' % (i, a) for i in range(21) for a in 'xyz']

# ---------------------------------------------------------------- 流程控制腳本（textDAT 'calib'，當 Python 模組用）
CALIB = r'''# 流程控制（不是每格跑）：
#   recenter()   重抓基準：讓 Hold CHOP 'base' 記住「現在這張臉」當作 0 點
#   face_on/off  臉出現/消失時由 face_watch 呼叫；臉消失超過 2 秒再出現 → 自動重抓基準
#   start()      校正 4 步（每步 2 秒），只有校正那 8 秒會每格取樣
#   save()/load() 把校正結果存成 / 讀回 JSON
import json, os
PROF_DIR = 'C:/td_envs/flp_tmp/profiles_td/'
STEP_SEC = 2.0     # 每步秒數
SKIP = 0.6         # 每步開頭 0.6 秒是反應時間，不取樣
STEPS = ['校正 1/4：放輕鬆、閉上嘴、看鏡頭',
         '校正 2/4：嘴巴張到最大',
         '校正 3/4：眉毛挑到最高',
         '校正 4/4：閉上眼睛']
CAL_PARS = ['Mouthclosed', 'Mouthmaxr', 'Eyeopen', 'Eyeclosed', 'Browrest', 'Browmax', 'Browpitchk',
            'Eyepitchk', 'Eyerollk', 'Blinkgamma']


def M():
    return me.parent()


def _v(opname, ch, default=0.0):
    o = M().op(opname)
    c = o.chan(ch) if o is not None else None
    return float(c.eval()) if c is not None else default


def has_face():
    return _v('raw', 'r_face') > 0.5


def _prompt(s):
    p = M().par.Calibprompt
    if p.eval() != s:
        p.val = s


# ---------- 基準 ----------
def _base_ok(v):
    # [CW] base_ok＝0 時 face 閘門關掉 → 肖像保持靜止，等新觀眾的基準抓好才開始動
    #      （原本等基準的那 0.5–4 秒，肖像是用「上一位觀眾的基準」在動 → 可能歪很大，抓到基準才彈回來）
    o = M().op('base_ok')
    if o is not None and o.par.const0value.eval() != v:
        o.par.const0value = v


def recenter():
    m = M()
    if has_face():
        m.op('base').par.holdpulse.pulse()
        m.store('pending_recenter', 0)
        _base_ok(1)
    else:
        m.store('pending_recenter', 1)      # 現在沒臉 → 等臉出現再抓


def face_on():
    m = M()
    lost = absTime.seconds - m.fetch('face_lost_t', -1e9, storeDefault=False)
    if m.fetch('pending_recenter', 1, storeDefault=False) or lost > 2.0:
        # [CW] 先標記「還沒抓到基準」：等待中臉閃掉一格（r_face 1→0→1）時，下一次 face_on 會重新開始等，
        #      不會因為 lost < 2 秒就整個跳過、一直沿用上一位觀眾的基準
        m.store('pending_recenter', 1)
        _base_ok(0)
        tok = m.fetch('settle_tok', 0, storeDefault=False) + 1
        m.store('settle_tok', tok)
        m.store('settle', dict(t0=absTime.seconds, hist=[]))
        run('args[0](args[1])', _settle, tok, delayFrames=6)


def _settle(tok):
    # 等頭「穩定＋大致正面」才抓基準（原本 3 格後就抓 → 觀眾剛走進來低頭時抓到 40° 的歪基準）
    # 條件：最近 0.5 秒 pitch/yaw 變化 < 3°，且 |yaw| < 20、pitch 在 -20~30；最多等 4 秒，超過就照抓
    # [CW] 穩定 1.5 秒以上但「不正面」也照抓：鏡頭在筆電、觀眾看投影牆 → 很多人的自然姿勢本來就偏 20°+，
    #      原本這些人一律要等滿 4 秒
    m = M()
    if m.fetch('settle_tok', 0, storeDefault=False) != tok or not has_face():
        return
    st = m.fetch('settle', None, storeDefault=False)
    if st is None:
        return
    p, y = _v('raw', 'r_pitch'), _v('raw', 'r_yaw')
    st['hist'] = (st['hist'] + [(p, y)])[-5:]
    m.store('settle', st)
    h = st['hist']
    el = absTime.seconds - st['t0']
    steady = len(h) >= 5 and max(a for a, b in h) - min(a for a, b in h) < 3 and max(b for a, b in h) - min(b for a, b in h) < 3
    if (steady and ((abs(y) < 20 and -20 < p < 30) or el > 1.5)) or el > 4.0:
        recenter()
    else:
        run('args[0](args[1])', _settle, tok, delayFrames=6)


def tick():
    # [CW] 每秒 1 次的保險（跟 gallery 的 tick 一樣）：如果哪次 face_watch 漏掉 0→1，
    #      有臉、還沒抓基準、又沒有在等 → 補叫一次 face_on。
    m = M()
    st = m.fetch('settle', None, storeDefault=False)
    waiting = st is not None and absTime.seconds - st['t0'] < 4.5
    if has_face() and m.fetch('pending_recenter', 1, storeDefault=False) and not waiting:
        face_on()


def face_off():
    M().store('face_lost_t', absTime.seconds)


# ---------- 校正 ----------
def _pct(a, q):
    a = sorted(a)
    if not a:
        return None
    k = (len(a) - 1) * q
    i = int(k)
    j = min(i + 1, len(a) - 1)
    return a[i] + (a[j] - a[i]) * (k - i)


def start():
    m = M()
    m.store('cal', dict(t0=absTime.seconds, based=False, rest_m=[], rest_e=[], rest_b=[], mouth=[], brow=[], eye=[],
                        run=True))
    _prompt(STEPS[0])
    run('args[0]()', _tick, delayFrames=1)


def _eye():
    return 0.5 * (_v('raw', 'r_eye_l') + _v('raw', 'r_eye_r'))


def _dbrow():
    return _v('raw', 'r_brow') - _v('base', 'r_brow')


def _tick():
    m = M()
    c = m.fetch('cal', None, storeDefault=False)
    if not c or not c.get('run'):
        return
    el = absTime.seconds - c['t0']
    step = int(el // STEP_SEC)
    if step >= 4:
        _finish(c)
        return
    _prompt(STEPS[step])
    if step == 0 and not c['based'] and el > 1.0 and has_face():
        m.op('base').par.holdpulse.pulse()      # 放鬆正視 → 順便重抓基準
        m.store('pending_recenter', 0)
        _base_ok(1)
        c['based'] = True
    if el - step * STEP_SEC >= SKIP and has_face():
        if step == 0:
            c['rest_m'].append(_v('raw', 'r_mouth'))
            c['rest_e'].append(_eye())
            if c['based'] and el > 1.1:
                c['rest_b'].append(_dbrow())
        elif step == 1:
            c['mouth'].append(_v('raw', 'r_mouth'))
        elif step == 2:
            c['brow'].append(_dbrow())
        else:
            c['eye'].append(_eye())
    run('args[0]()', _tick, delayFrames=1)


def _finish(c):
    m = M()
    c['run'] = False
    p = m.par
    got = []
    if c['rest_m']:
        p.Mouthclosed = round(_pct(c['rest_m'], 0.5), 4); got.append('閉嘴')
    if c['rest_e']:
        # 新公式的 Eyeopen 是「開始算閉眼的點」＝正視張眼 × 0.67（實測 0.39 → 0.26）
        p.Eyeopen = round(0.67 * _pct(c['rest_e'], 0.5), 4); got.append('張眼')
    if c['rest_b']:
        p.Browrest = round(_pct(c['rest_b'], 0.5), 4)
    if c['mouth']:
        v = _pct(c['mouth'], 0.9)
        if v > p.Mouthclosed.eval() + 0.01:
            p.Mouthmaxr = round(v, 4); got.append('張嘴')
    if c['brow']:
        v = _pct(c['brow'], 0.9)
        if v > p.Browrest.eval() + 0.005:
            p.Browmax = round(v, 4); got.append('挑眉')
    if c['eye']:
        v = _pct(c['eye'], 0.1)
        if v < p.Eyeopen.eval() - 0.02:
            p.Eyeclosed = round(v, 4); got.append('閉眼')
    # 保險（Gemini 審查 G8）：某一步失敗時舊值可能比新的閉嘴/張眼值還「反」→ 對應會顛倒，強制拉開
    if p.Mouthmaxr.eval() <= p.Mouthclosed.eval() + 0.01:
        p.Mouthmaxr = round(p.Mouthclosed.eval() + 0.08, 4)
    if p.Eyeclosed.eval() >= p.Eyeopen.eval() - 0.02:
        p.Eyeclosed = round(max(0.0, p.Eyeopen.eval() - 0.2), 4)
    m.store('cal_result', dict(got=got, n=dict((k, len(c[k])) for k in ('rest_m', 'mouth', 'brow', 'eye'))))
    if len(got) >= 4:
        _prompt('校正完成！')
        save()
    elif got:
        _prompt('校正部分完成（%s），其他維持原值' % '、'.join(got))
    else:
        _prompt('校正失敗：沒看到臉，請再試一次')
    run('args[0]()', _prompt, '', delayFrames=int(2.5 * me.time.rate))


# ---------- 存 / 讀 JSON ----------
def _path():
    name = (M().par.Calibname.eval() or 'default').strip()
    return PROF_DIR + name + '.json'


def save():
    os.makedirs(PROF_DIR, exist_ok=True)
    d = dict((k, float(getattr(M().par, k).eval())) for k in CAL_PARS)
    with open(_path(), 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return _path()


def load():
    pth = _path()
    if not os.path.exists(pth):
        _prompt('找不到設定檔 ' + os.path.basename(pth))
        return False
    d = json.load(open(pth, encoding='utf-8'))
    for k in CAL_PARS:
        if k in d:
            setattr(M().par, k, float(d[k]))
    # 12/03 以前的設定檔 Eyeopen＝正視張眼值（≈0.39）；新公式要 ×0.67
    if 'Eyepitchk' not in d and M().par.Eyeopen.eval() > 0.3:
        M().par.Eyeopen = round(0.67 * M().par.Eyeopen.eval(), 4)
    return True
'''

PAREXEC = r'''# 參數按鈕 → 呼叫 calib 模組（只有按的那一下才會跑）
def onPulse(par):
    c = mod('calib')
    n = par.name
    if n == 'Recenter':
        c.recenter()
    elif n == 'Calibstart':
        c.start()
    elif n == 'Profilesave':
        c.save()
    elif n == 'Profileload':
        c.load()
    return
'''

TICKEXEC = r'''# [CW] 每秒 1 次（tick 是 1Hz 方波）：補漏掉的 face_on
def onOffToOn(channel, sampleIndex, val, prev):
    mod('calib').tick()
    return
'''

FACEWATCH = r'''# 盯著 r_face：0→1（臉出現）、1→0（臉消失）各呼叫一次，不是每格跑
def onOffToOn(channel, sampleIndex, val, prev):
    mod('calib').face_on()
    return

def onOnToOff(channel, sampleIndex, val, prev):
    mod('calib').face_off()
    return
'''

NOTES = [  # (名稱, 欄0, 欄1(含), 列0, 列1(含), 區塊色, 標題, 內文)
    ('note_in', 0, 3, 0, 4, 'in', '① 輸入：AI 引擎送來的原始數字',
     '從 osc_raw（OSC 7020）抓 r_* / s_* / eng_* 頻道。\n'
     'newest：Lag=0，把一格內收到的好幾筆壓成「最新 1 筆」。\n'
     'in_default：還沒收到資料時的預設值（沒臉、照片靜止）；merge 時真資料優先。\n'
     'face：有沒有臉（0/1），用 Lag 變成慢慢淡入淡出，後面「沒臉回 0」就乘它。\n'
     'face_watch：臉出現/消失時才呼叫腳本（臉消失 >2 秒再出現 → 自動重抓基準）。'),
    ('note_base', 4, 6, 0, 7, 'base', '② 基準：記住「你正常看鏡頭的樣子」',
     'base 是 Hold CHOP：按 Recenter（或臉回來、校正第 1 步）時拍一張「快照」記住當下的角度、位置、表情。\n'
     'delta = 現在 − 基準，所以你正視鏡頭時＝0，肖像也不動。\n'
     'scale_ratio = 現在頭大小 ÷ 基準頭大小。'),
    ('note_brow', 7, 10, 0, 1, 'brow', '③ 挑眉補償',
     'AI 會把「挑眉」誤認成「抬頭」。\n'
     '所以：pitch 修正 = pitch + Browpitchk(35) × 挑眉量（只算往上挑的部分，Limit 把負的切成 0）。'),
    ('note_group', 7, 10, 3.25, 17, 'brow', '③ 分組：位移、縮放、表情 63 個、嘴眼眉',
     '表情 63 個頻道（21 點 × xyz）用 Select 萬用字元分 5 組：\n'
     '眉 01,02｜嘴 06,12,14,17,19,20 的 x,z｜嘴的 y｜眼 11,13,15,16,18｜其他。\n'
     '下面三條：嘴張開、眼睛（左右平均）、眉毛高度，準備換算成 0~1。'),
    ('note_gain', 11, 12, 0, 17, 'gain', '④ 增益（放大縮小幅度）',
     '角度 × Rotpitch/Rotyaw/Rotroll；位移 × Moveamt(0.3)；縮放 × Scalefollow（預設 0＝鎖住）。\n'
     '表情：眉 × Expbrow；嘴 xz × Lipkeepxz×Expmouth；嘴 y × Lipkeepy×Expmouth；眼 × 0（眼睛交給 c_eye）；其他 × 1。\n'
     '嘴/眼/眉：用 Math 的 Range 把「閉→張」換成 0→1（數值在「校正」頁）。'),
    ('note_limit', 13, 14, 0, 17, 'limit', '⑤ 限制',
     '角度最多 ±40 度（Limit clamp），避免肖像轉到崩壞。\n'
     '位移死區：小於 0.018 的晃動當作 0（= 原值 − 夾在 ±0.018 內的部分）。\n'
     '縮放最多 ±30%；0~1 的訊號夾在 0~1。'),
    ('note_gate', 15, 15, 0, 17, 'gate', '⑥ 沒臉回 0',
     '全部差值 × face（0~1）。\n沒臉時慢慢回到 0＝肖像回到原本照片，不會卡在怪表情。'),
    ('note_smooth', 16, 16, 0, 17, 'smooth', '⑦ 平滑（One Euro）',
     'Filter CHOP type=oneeuro：慢動作很穩、快動作跟得上。\n'
     'Smoothrot / Smoothexp 越大越穩但越慢。\n（AI 一秒只更新約 9 次，數字是一格一格跳的，靠這裡變順。）'),
    ('note_out', 17, 22, 0, 17, 'out', '⑧ 輸出',
     'c_pitch… = 基準 + 處理後差值（絕對角度）；c_bpitch… = 基準。\n'
     'c_lip = 照片嘴 + 張嘴0~1 ×(Mouthmax − 照片嘴)；c_eye = 照片眼 ×(1 − 閉眼0~1)。\n'
     'oscout：OSC 送到 127.0.0.1:7021 給 AI 引擎。\n'
     'out_norm：face, mouth01, blink01, brow01, pitch, yaw, roll（給 compose 特效）。'),
    ('note_calib', 0, 6, 19, 21, 'calib', '⑨ 校正 / 存讀設定（腳本，只有按按鈕時才跑）',
     '「校正」頁按 Calibstart：4 步各 2 秒 ①放鬆閉嘴正視 ②嘴張最大 ③眉挑最高 ④閉眼。\n'
     '量到的數字自動寫回 Mouthclosed / Mouthmaxr / Browmax / Eyeclosed / Eyeopen，並存成 JSON。\n'
     'Calibprompt 是給畫面顯示的提示字。Profilesave / Profileload：C:/td_envs/flp_tmp/profiles_td/<Calibname>.json'),
]


def _sp(o, name, v):
    try:
        setattr(o.par, name, v)
    except Exception:
        pass


def build(parent, name='motion'):
    old = parent.op(name)
    if old is not None:
        old.destroy()
    M = parent.create(td.baseCOMP, name)
    M.color = (0.25, 0.45, 0.3)
    M.comment = 'v8 motion：原始臉部數字 → c_* 控制值（OSC 7021）'
    _pars(M)

    def mk(t, n, col, row, **kw):
        o = M.create(getattr(td, t), n)
        o.nodeX, o.nodeY = int(col * GX), int(-row * GY)
        for k, v in kw.items():
            if isinstance(v, str) and v.startswith('='):
                getattr(o.par, k).expr = v[1:]
            else:
                setattr(o.par, k, v)
        return o

    def w(src, dst, i=0):
        dst.inputConnectors[i].connect(src)

    def const(n, col, row, d):
        c = mk('constantCHOP', n, col, row)
        c.seq.const.numBlocks = len(d)
        for i, (k, v) in enumerate(d.items()):
            c.par['const%dname' % i] = k
            if isinstance(v, str):
                c.par['const%dvalue' % i].expr = v
            else:
                c.par['const%dvalue' % i] = v
        return c

    def sel(n, col, row, src, chans, **kw):
        o = mk('selectCHOP', n, col, row, channames=chans, **kw)
        o.par.chops = src.name
        return o

    def math(n, col, row, a, b=None, **kw):
        o = mk('mathCHOP', n, col, row, **kw)
        w(a, o, 0)
        if b is not None:
            w(b, o, 1)
        return o

    def limit(n, col, row, a, lo, hi):
        o = mk('limitCHOP', n, col, row, type='clamp')
        for k, v in (('min', lo), ('max', hi)):
            if isinstance(v, str):
                getattr(o.par, k).expr = v.lstrip('=')
            else:
                setattr(o.par, k, v)
        w(a, o)
        return o

    def euro(n, col, row, a, smoothpar, beta):
        o = mk('filterCHOP', n, col, row, type='oneeuro', speedcoeff=beta)
        o.par.cutoff.expr = '2.0 / max(parent().par.%s, 0.05)' % smoothpar
        w(a, o)
        return o

    def rename(n, col, row, a, fr, to):
        o = mk('renameCHOP', n, col, row, renamefrom=fr, renameto=to)
        w(a, o)
        return o

    # ① 輸入 ------------------------------------------------------------
    in_raw = mk('selectCHOP', 'in_raw', 0, 0, channames='r_* s_* eng_*')
    in_raw.par.chops.expr = 'parent().par.Rawchop'
    dflt = dict(r_face=0, r_pitch=0, r_yaw=0, r_roll=0, r_tx=0, r_ty=0, r_scale=1, r_mouth=0, r_eye_l=0.32,
                r_eye_r=0.32, r_brow=0)
    for n in EXP_NAMES:
        dflt[n] = 0
    dflt.update(s_lip=-1, s_eye=-1, eng_state=0)
    in_default = const('in_default', 0, 1.2, dflt)
    # Lag=0：把一格內收到的好幾筆壓成「最新 1 筆」，並變成「即時」資料。
    # 注意：即時(OSC)和固定(Constant)的 CHOP 直接合併/相減，時間範圍對不齊，樣本會越來越多 → 兩邊都先過 Lag=0
    newest = mk('lagCHOP', 'newest', 1, 0, lag1=0, lag2=0)
    w(in_raw, newest)
    dflt_now = mk('lagCHOP', 'default_now', 1, 1.2, lag1=0, lag2=0)
    w(in_default, dflt_now)
    in_merge = mk('mergeCHOP', 'in_merge', 2, 0, duplicate='first')
    w(newest, in_merge, 0)
    w(dflt_now, in_merge, 1)
    raw = mk('nullCHOP', 'raw', 3, 0)
    w(in_merge, raw)
    sel_face = sel('sel_face', 1, 3, raw, 'r_face')
    # [CW] 基準閘門：base_ok（腳本控制 0/1）× r_face → 等基準時肖像不動。Constant 先過 Lag=0 再相乘（時間範圍才對得齊）
    base_ok = const('base_ok', 0, 2.2, {'base_ok': 1})
    base_ok_now = mk('lagCHOP', 'base_ok_now', 1, 2.2, lag1=0, lag2=0)
    w(base_ok, base_ok_now)
    face_gate = math('face_gate', 2, 2.2, sel_face, base_ok_now, chopop='mul')
    face_soft = mk('lagCHOP', 'face_soft', 2, 3, lag1=0.25, lag2=0.5, lagunit='seconds')
    w(face_gate, face_soft)
    face = mk('nullCHOP', 'face', 3, 3)
    w(face_soft, face)
    fw = mk('chopexecuteDAT', 'face_watch', 1, 4.4, chop='sel_face', channel='r_face',
            offtoon=True, ontooff=True, valuechange=False)
    fw.text = FACEWATCH
    # [CW] 1Hz 保險（參數跟 gallery 的 tick 完全一樣）
    tk = mk('lfoCHOP', 'tick', 0, 5.4, wavetype='square', frequency=1, amp=0.5, offset=0.5, timeslice=True,
            channelname='tick')
    tx = mk('chopexecuteDAT', 'tick_exec', 1, 5.4, chop='tick', offtoon=True, ontooff=False, valuechange=False)
    tx.text = TICKEXEC

    # ② 基準 ------------------------------------------------------------
    track = sel('sel_track', 4, 0, raw, 'r_pitch r_yaw r_roll r_tx r_ty r_scale r_brow r_e*')
    base = mk('holdCHOP', 'base', 5, 1.2)
    w(track, base)
    # Hold 的輸出時間範圍跟即時資料不同，直接相減會讓樣本數一直變多（越跑越慢）→ 先用 Lag=0 變成「現在這 1 筆」
    base_now = mk('lagCHOP', 'base_now', 6, 1.2, lag1=0, lag2=0)
    w(base, base_now)
    delta = math('delta', 6, 0, track, base_now, chopop='sub', match='name')
    sc_now = sel('scale_now', 5, 6, raw, 'r_scale')
    sc_base = sel('scale_base', 5, 7, base_now, 'r_scale')
    sc_base_safe = limit('scale_base_safe', 5, 7.6, sc_base, 0.1, 100)   # [CW S9] 還沒抓基準時 Hold=0 → 除以 0 → NaN 卡住平滑
    sc_ratio = math('scale_ratio', 6, 6, sc_now, sc_base_safe, chopop='div')

    # ③ 挑眉補償（角度那一條）-------------------------------------------
    d_rot = sel('d_rot', 7, 0, delta, 'r_pitch r_yaw r_roll')
    b4p = sel('brow_for_pitch', 7, 1, delta, 'r_brow', renamefrom='r_brow', renameto='r_pitch')
    b_pos = limit('brow_up_only', 8, 1, b4p, 0, 1)
    b_k = math('brow_k', 9, 1, b_pos, gain='=parent().par.Browpitchk')
    pfix = math('pitch_fix', 10, 0, d_rot, b_k, chopop='add', match='name')

    # ④ 增益 / ⑤ 限制 / ⑥ 沒臉 / ⑦ 平滑 / ⑧ 輸出：角度 ----------------
    rgv = const('rot_gainval', 11, 1.2, {'r_pitch': 'parent().par.Rotpitch', 'r_yaw': 'parent().par.Rotyaw',
                                         'r_roll': 'parent().par.Rotroll'})
    rgv_now = mk('lagCHOP', 'rot_gainval_now', 12, 1.2, lag1=0, lag2=0)
    w(rgv, rgv_now)
    rg = math('rot_gain', 12, 0, pfix, rgv_now, chopop='mul')
    rl = limit('rot_limit', 13, 0, rg, -40, 40)
    rn = math('rot_noface', 15, 0, rl, face, chopop='mul')
    rs = euro('rot_smooth', 16, 0, rn, 'Smoothrot', 0.05)
    b_rot = sel('base_rot', 17, 1.2, base_now, 'r_pitch r_yaw r_roll')
    r_abs = math('rot_abs', 18, 0, rs, b_rot, chopop='add')
    rot_c = rename('rot_c', 19, 0, r_abs, 'r_*', 'c_*')
    base_c = rename('base_c', 19, 1.2, b_rot, 'r_*', 'c_b*')

    # 位移 ---------------------------------------------------------------
    d_mv = sel('d_move', 7, 3, delta, 'r_tx r_ty')
    mg = math('move_gain', 11, 3, d_mv, gain='=parent().par.Moveamt')
    mclip = limit('move_dz_clip', 13, 4.2, mg, '=-0.018 * parent().par.Moveamt', '=0.018 * parent().par.Moveamt')
    mdead = math('move_dead', 14, 3, mg, mclip, chopop='sub')
    w(mg, mclip)
    mn = math('move_noface', 15, 3, mdead, face, chopop='mul')
    ms = euro('move_smooth', 16, 3, mn, 'Smoothrot', 0.0)
    move_c = rename('move_c', 17, 3, ms, 'r_*', 'c_*')

    # 縮放 ---------------------------------------------------------------
    sg = math('scale_gain', 11, 6, sc_ratio, preoff=-1, gain='=parent().par.Scalefollow')
    sl = limit('scale_limit', 13, 6, sg, -0.3, 0.3)
    sn = math('scale_noface', 15, 6, sl, face, chopop='mul')
    ss = euro('scale_smooth', 16, 6, sn, 'Smoothrot', 0.0)
    s1 = math('scale_plus1', 17, 6, ss, postoff=1)
    scale_c = rename('scale_c', 18, 6, s1, 'r_scale', 'c_scale')

    # 表情 63 ------------------------------------------------------------
    def pats(idx, axes='*'):
        return ' '.join('r_e%02d%s' % (i, axes) for i in idx)
    groups = [
        ('g_brow', pats(G_BROW), '=parent().par.Expbrow'),
        ('g_mouth_xz', pats(G_MOUTH, '[xz]'), '=parent().par.Lipkeepxz * parent().par.Expmouth'),
        ('g_mouth_y', pats(G_MOUTH, 'y'), '=parent().par.Lipkeepy * parent().par.Expmouth'),
        ('g_eye', pats(G_EYE), 0.0),
        ('g_other', pats(G_OTHER), 1.0),
    ]
    exp_merge = mk('mergeCHOP', 'exp_merge', 12, 10)
    for k, (gn, pat, gain) in enumerate(groups):
        g = sel(gn, 7, 8 + k, delta, pat)
        gm = math(gn.replace('g_', 'x_'), 11, 8 + k, g, gain=gain)
        w(gm, exp_merge, k)
    en = math('exp_noface', 15, 10, exp_merge, face, chopop='mul')
    es = euro('exp_smooth', 16, 10, en, 'Smoothexp', 0.0)
    exp_c = rename('exp_c', 17, 10, es, 'r_e*', 'c_e*')

    # 嘴 / 眼 / 眉 → 0~1 --------------------------------------------------
    s_m = sel('sel_mouth', 7, 14, raw, 'r_mouth', renamefrom='r_mouth', renameto='mouth01')
    s_e = sel('sel_eye', 7, 15, raw, 'r_eye_l r_eye_r')
    e_avg = math('eye_avg', 8, 15, s_e, chanop='avg')
    e_ren = rename('eye_name', 9, 15, e_avg, '*', 'blink01')
    s_b = sel('sel_brow', 7, 16, delta, 'r_brow', renamefrom='r_brow', renameto='brow01')
    # 嘴：死區 0.08 直接算進 Range（從「閉嘴 + 8%」開始才算張嘴）
    m01 = math('mouth01', 11, 14, s_m, fromrange1='=parent().par.Mouthclosed + 0.08 * (parent().par.Mouthmaxr - parent().par.Mouthclosed)',
               fromrange2='=parent().par.Mouthmaxr', torange1=0, torange2=1)
    # 眨眼（12/03 修低頭誤判；Gemini 第5題公式，test_me_rt.mp4 實測誤判 18→2 格、真眨眼仍 1.0）
    # 低頭（pitch 差值為正）/歪頭時眼睛看起來變小 → 起跳點 Eyeopen 跟著下移；再用 pow(Blinkgamma) 壓掉半閉雜訊
    b01 = mk('expressionCHOP', 'blink01', 11, 15)
    w(e_ren, b01)
    b01.par.expr0expr.expr = (
        "(lambda e, dp, dr, P: (lambda eff: min(1.0, max(0.0, (eff - e) / max(0.05, eff - P.Eyeclosed.eval()))) ** P.Blinkgamma.eval())"
        "(max(0.11, P.Eyeopen.eval() - min(0.13, P.Eyepitchk.eval() * max(0.0, dp)) - min(0.06, P.Eyerollk.eval() * abs(dr)))))"
        "(me.inputVal, op('delta')['r_pitch'].eval(), op('delta')['r_roll'].eval(), parent().par)")
    w01 = math('brow01', 11, 16, s_b, fromrange1='=parent().par.Browrest', fromrange2='=parent().par.Browmax',
               torange1=0, torange2=1)
    fm = mk('mergeCHOP', 'feat_merge', 14, 15)
    for k, (src, n) in enumerate(((m01, 'mouth_clamp'), (b01, 'blink_clamp'), (w01, 'brow_clamp'))):
        lm = limit(n, 13, 14 + k, src, 0, 1)
        w(lm, fm, k)
    fn = math('feat_noface', 15, 15, fm, face, chopop='mul')
    fs = euro('feat_smooth', 16, 15, fn, 'Smoothexp', 0.0)
    photo = sel('photo', 16, 17, raw, 's_lip s_eye')
    le_names = const('lipeye_names', 17, 17, {'c_lip': 0, 'c_eye': 0})
    le_now = mk('lagCHOP', 'lipeye_now', 17, 16, lag1=0, lag2=0)
    w(le_names, le_now)
    lipeye = mk('expressionCHOP', 'lipeye', 18, 16)
    w(le_now, lipeye)
    lipeye.seq.expr.numBlocks = 2
    lipeye.par.expr0expr.expr = ("(lambda s, m: s + min(max(m, 0.0), 1.0) * max(0.0, parent().par.Mouthmax - s) if s >= 0 else -1.0)"
                            "(op('photo')['s_lip'].eval(), op('feat_smooth')['mouth01'].eval())")
    lipeye.par.expr1expr.expr = ("(lambda s, b: s * (1.0 - b) if s >= 0 else -1.0)"
                            "(op('photo')['s_eye'].eval(), op('feat_smooth')['blink01'].eval())")

    # out_norm（給 compose）---------------------------------------------
    n_rot = rename('norm_rot', 17, 13, rs, 'r_*', '*')
    n_face = rename('norm_face', 17, 12, face, 'r_face', 'face')
    nm = mk('mergeCHOP', 'norm_merge', 18, 13)
    w(n_face, nm, 0); w(fs, nm, 1); w(n_rot, nm, 2)
    mk('nullCHOP', 'out_norm', 19, 13)
    w(nm, M.op('out_norm'))

    # 最後合併 → OSC 7021 ------------------------------------------------
    om = mk('mergeCHOP', 'out_merge', 20, 6)
    for k, src in enumerate((rot_c, base_c, move_c, scale_c, lipeye, exp_c)):
        w(src, om, k)
    oc = mk('nullCHOP', 'out_c', 21, 6)
    w(om, oc)
    oo = mk('oscoutCHOP', 'oscout', 22, 6, netaddress='127.0.0.1', sendrate=False, format='sample')
    oo.par.port.expr = 'parent().par.Outport'
    oo.par.active.expr = 'parent().par.Outactive'
    w(oc, oo)

    # ⑨ 校正 / 腳本 -------------------------------------------------------
    cal = mk('textDAT', 'calib', 1, 20)
    cal.text = CALIB
    pe = mk('parameterexecuteDAT', 'par_exec', 3, 20, pars='Recenter Calibstart Profilesave Profileload',
            valuechange=False, onpulse=True)
    pe.par.op = '..'
    pe.text = PAREXEC

    _notes(M)
    return M


def _pars(M):
    pg = M.appendCustomPage('動作')

    def fl(page, n, label, v, lo, hi):
        p = page.appendFloat(n, label=label)[0]
        p.default = v; p.val = v; p.normMin = lo; p.normMax = hi
        return p
    fl(pg, 'Rotpitch', '點頭幅度', 1.0, 0, 1.5)
    fl(pg, 'Rotyaw', '左右轉頭幅度', 1.0, 0, 1.5)
    fl(pg, 'Rotroll', '歪頭幅度', 1.0, 0, 1.5)
    fl(pg, 'Moveamt', '頭部位移幅度', 0.3, 0, 1)
    fl(pg, 'Scalefollow', '前後縮放跟隨', 0.0, 0, 0.3)
    fl(pg, 'Expbrow', '眉毛表情幅度', 1.0, 0, 1.5)
    fl(pg, 'Expmouth', '嘴部表情幅度', 1.0, 0, 1.5)
    fl(pg, 'Lipkeepxz', '嘴角橫向保留 XZ', 0.7, 0, 1)
    fl(pg, 'Lipkeepy', '嘴唇縱向保留 Y', 0.3, 0, 1)
    fl(pg, 'Mouthmax', '畫中最大張嘴', 0.55, 0.2, 1)
    fl(pg, 'Browpitchk', '挑眉→抬頭補償', 35.0, 0, 80)
    fl(pg, 'Smoothrot', '頭部平滑', 1.0, 0, 2)
    fl(pg, 'Smoothexp', '表情平滑', 1.0, 0, 2)
    pg.appendPulse('Recenter', label='重新抓基準（正視鏡頭時按）')

    pc = M.appendCustomPage('校正')
    pc.appendPulse('Calibstart', label='開始校正（4 步 × 2 秒）')
    p = pc.appendStr('Calibname', label='設定檔名稱')[0]; p.default = 'default'; p.val = 'default'
    p = pc.appendStr('Calibprompt', label='校正提示（給畫面顯示）')[0]; p.default = ''; p.val = ''
    fl(pc, 'Mouthclosed', '閉嘴值 r_mouth', 0.001, 0, 0.05)   # 12/03 實測閉嘴 0~0.0009
    fl(pc, 'Mouthmaxr', '張最大值 r_mouth', 0.09, 0.02, 0.3)   # 12/03 實測張最大 0.093
    fl(pc, 'Eyeopen', '開始閉眼點（正視張眼×0.67）', 0.26, 0.1, 0.5)   # 12/03 實測正視 0.38、低頭 0.18
    fl(pc, 'Eyeclosed', '閉眼值', 0.04, 0, 0.3)   # 12/03 實測閉眼 0.005
    fl(pc, 'Eyepitchk', '低頭時閉眼點下移（每度）', 0.0045, 0, 0.01)
    fl(pc, 'Eyerollk', '歪頭時閉眼點下移（每度）', 0.0018, 0, 0.005)
    fl(pc, 'Blinkgamma', '半閉雜訊壓平（次方）', 1.6, 1, 3)
    fl(pc, 'Browrest', '眉放鬆（相對基準）', 0.0, -0.05, 0.05)
    fl(pc, 'Browmax', '眉挑最高（相對基準）', 0.09, 0.005, 0.15)   # 12/03 實測挑眉 +0.107
    pc.appendPulse('Profilesave', label='存設定檔 JSON')
    pc.appendPulse('Profileload', label='讀設定檔 JSON')

    pl = M.appendCustomPage('連線')
    p = pl.appendStr('Rawchop', label='原始資料 CHOP')[0]; p.default = '/project1/osc_raw'; p.val = '/project1/osc_raw'
    p = pl.appendInt('Outport', label='送回引擎的埠')[0]; p.default = 7021; p.val = 7021
    p = pl.appendToggle('Outactive', label='送出 OSC')[0]; p.default = True; p.val = True


def _note_rects():
    """每張便利貼的 (x0, bot, w, h)；從第 0 列開始的幾張用同一個上緣，看起來整齊"""
    out = []
    for (n, c0, c1, r0, r1, col, title, body) in NOTES:
        x0 = int(c0 * GX) - 40
        x1 = int((c1 + 1) * GX) - 50
        width = x1 - x0
        lines = 2 + sum(max(1, -(-len(ln) * 16 // max(width - 20, 100))) for ln in body.split(chr(10)))
        top = int(-r0 * GY) + 140 + 24 * lines   # 上方留白給標題+說明文字
        bot = int(-r1 * GY) - 50
        out.append([n, x0, bot, width, top, r0])
    top0 = max(r[4] for r in out if r[5] == 0)
    for r in out:
        if r[5] == 0:
            r[4] = top0
    return dict((r[0], (r[1], r[2], r[3], r[4] - r[2])) for r in out)


def _notes(M):
    rects = _note_rects()
    for (n, c0, c1, r0, r1, col, title, body) in NOTES:
        x0, bot, wd, ht = rects[n]
        try:
            a = M.create(td.annotateCOMP, n)
            a.nodeX, a.nodeY = x0, bot
            a.nodeWidth, a.nodeHeight = wd, ht
            _sp(a, 'Titletext', title)
            _sp(a, 'Bodytext', body)
            for pn, v in zip(('Backcolorr', 'Backcolorg', 'Backcolorb'), BG[col]):
                _sp(a, pn, v)
            _sp(a, 'Backcoloralpha', 0.35)
        except Exception:
            t = M.create(td.textDAT, n)
            t.nodeX, t.nodeY = x0, bot + ht - 120
            t.text = title + chr(10) + body
