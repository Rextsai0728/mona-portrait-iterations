# -*- coding: utf-8 -*-
"""
extra3/popout_build.py — 破框待機模式（attract loop + 3D pop-out 錯覺）
參考 @eero.visuals：畫面上下黑邊 + 中間畫框，頭故意畫到框外、蓋住黑邊 → 大腦以為頭穿出螢幕。

用法（主 build 整合時）：
    g = _load_module('extra3/popout_build'); po = g['build'](P)
    然後把 po.op('out1') 接到 OUT 之前（或當 fx_switcher 的一個模式）。
輸入全部是「參數」（不用接線）：Portrait（TOP）、Headmask（TOP，用 alpha）、Cleanbg（TOP，可空）、Idlechop（CHOP，頻道 idle）。
輸出：out1（TOP 1280×800）、attract_c（CHOP：CSV 劇本的 c_pitch c_yaw c_roll c_lip c_eye × idle，給 motion 之後接）。

兩種動畫（參數 Mode）：
  lfo ＝ LFO/Noise/Lag 自動「探頭→停→縮一點→停」；
  csv ＝ Gemini 寫的 50 秒劇本 attract_loop.csv（head_scale / head_dx / head_dy），回到待機時從 t=0 重播。
動畫全部在 CHOP 裡；只有「CSV 換檔/改表」時跑一次 Python 把關鍵影格烘成每 0.05 秒一列的表。
idle=0 → 約 0.6 秒內頭縮回原位、和肖像逐像素對齊（gate 會被「吸」到剛好 0）。
Claude 無頭 TD 2025.33230 實測過（測試腳本 v8_nodes/test/P_scripts/t_P_popout.py）。
"""
try:
    from td import *  # noqa: F401,F403
except Exception:
    pass
import os
import td

GX, GY = 200, 150
OW, OH = 1280, 800          # 投影輸出（TD 非商業版上限 1280）
FW = "int(%d * parent().par.Framew)" % OW      # 框內肖像寬（px）
FH = "int(%d * parent().par.Frameh)" % OH      # 框內肖像高（px）
GATE = "(op('gate')['gate'] or 0)"     # 沒頻道時當 0（不報錯）
A = "op('anim')['%s']"
L = "op('csv_lookup')['t%s']"     # Lookup CHOP 會把 index 頻道名 t 加在前面
POSE = "op('pose')['%s']"
MA = "float(op('mask_auto')['%s'] or 0)"
try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except Exception:
    HERE = 'C:/Users/21123/OneDrive/Desktop/Touch Designer/td_digital_human/build/lp_nodes/extra3'
CSV_DEFAULT = (HERE.replace('\\', '/') + '/attract_loop.csv')
CSV_COLS = ('head_scale', 'head_dx', 'head_dy', 'c_pitch', 'c_yaw', 'c_roll', 'c_lip', 'c_eye')

BG = {'in': (0.25, 0.32, 0.45), 'mask': (0.40, 0.30, 0.45), 'anim': (0.25, 0.40, 0.30), 'csv': (0.25, 0.38, 0.42),
      'out': (0.45, 0.35, 0.20)}

# 烘焙：CSV 關鍵影格（不等距 + 每列自己的 ease）→ 每 Step 秒一列的等距表（給 DAT to CHOP + Lookup CHOP 用）
BAKE = r'''import math
COLS = %r
STEP = 0.05
def _ease(name, u):
    u = min(max(u, 0.0), 1.0)
    n = (name or '').strip()
    if n == 'linear': return u
    if n == 'ease_in_out_sine': return 0.5 - 0.5 * math.cos(math.pi * u)
    if n == 'ease_out_quad': return 1 - (1 - u) ** 2
    if n == 'ease_in_out_quad': return 2 * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 2 / 2
    if n == 'ease_out_cubic': return 1 - (1 - u) ** 3
    if n == 'ease_in_out_cubic': return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2
    return 0.5 - 0.5 * math.cos(math.pi * u)
def bake():
    c = parent()
    src = c.op('csv_src'); dst = c.op('csv_baked')
    try:
        head = [str(x.val).replace('\ufeff', '').strip() for x in src.row(0)]
        ti = head.index('t_sec'); ei = head.index('ease') if 'ease' in head else -1
        ci = [head.index(k) if k in head else -1 for k in COLS]
        keys = []
        for r in range(1, src.numRows):
            try:
                t = float(src[r, ti].val)
            except Exception:
                continue
            v = []
            for k, i in zip(COLS, ci):
                try: v.append(float(src[r, i].val) if i >= 0 else (1.0 if k == 'head_scale' else 0.0))
                except Exception: v.append(1.0 if k == 'head_scale' else 0.0)
            keys.append((t, v, src[r, ei].val if ei >= 0 else ''))
        keys.sort(key=lambda k: k[0])
        if len(keys) < 2:
            raise ValueError('CSV 少於 2 列')
    except Exception as ex:
        c.par.Csvstatus = 'CSV 讀取失敗：%%s' %% ex
        return
    t0, t1 = keys[0][0], keys[-1][0]
    n = int(round((t1 - t0) / STEP)) + 1
    dst.clear(); dst.appendRow(list(COLS))
    j = 0
    for s in range(n):
        t = t0 + s * STEP
        while j < len(keys) - 2 and t > keys[j + 1][0]:
            j += 1
        (ta, va, _), (tb, vb, eb) = keys[j], keys[j + 1]
        u = _ease(eb, (t - ta) / max(tb - ta, 1e-6))
        dst.appendRow(['%%.5f' %% (a + (b - a) * u) for a, b in zip(va, vb)])
    c.par.Csvlen = round(t1 - t0, 3)
    c.par.Csvstatus = 'OK：%%d 個關鍵影格，%%.1f 秒' %% (len(keys), t1 - t0)
def reload():
    c = parent(); s = c.op('csv_src')
    s.par.file = c.par.Csvfile.eval()
    s.par.loadonstartpulse.pulse()
    run("op(args[0]).module.bake()", me.path, delayFrames=2)
''' % (CSV_COLS,)

# ---- 12/03 修：遮罩自適應＋頭位置自動量＋脖子羽化（GLSL，全部在 GPU，不讀回 CPU）
# 1×1 統計：AI 遮罩的最大值 / 平均（判斷「太淡」或「引擎退回全白」）
GLSL_ASTAT = '''// AI 遮罩統計（輸出 1x1）：r = 最大值, g = 平均
out vec4 fragColor;
void main() {
    float mx = 0.0, sm = 0.0;
    const int N = 40;
    for (int j = 0; j < N; j++) for (int i = 0; i < N; i++) {
        float a = texture(sTD2DInputs[0], (vec2(i, j) + 0.5) / float(N)).r;
        mx = max(mx, a); sm += a;
    }
    fragColor = TDOutputSwizzle(vec4(mx, sm / float(N * N), 0.0, 1.0));
}
'''
# 遮罩混合：AI 遮罩照最大值拉伸；太淡 / 全白 → 改用備援遮罩（引擎的 fill.png ＝ 頭＋頭髮範圍）
GLSL_MIX = '''// uA: x = AI 遮罩最大值, y = 用備援(0..1), z/w = 門檻（佔最大值比例）
uniform vec4 uA;
out vec4 fragColor;
void main() {
    float a = texture(sTD2DInputs[0], vUV.st).r;
    float mx = max(uA.x, 0.05);
    float m = smoothstep(uA.z * mx, uA.w * mx, a);
    float f = texture(sTD2DInputs[1], vUV.st).r;
    m = mix(m, f, clamp(uA.y, 0.0, 1.0));
    fragColor = TDOutputSwizzle(vec4(m));
}
'''
# 頭的位置（輸出 1x1）：r = 面積, g = Σm·v, b = Σm·v², a = Σm·u → 重心＋上下範圍（給自動放大倍率、下巴支點）
GLSL_MOM = '''out vec4 fragColor;
void main() {
    vec4 acc = vec4(0.0);
    const int N = 40;
    for (int j = 0; j < N; j++) for (int i = 0; i < N; i++) {
        vec2 uv = (vec2(i, j) + 0.5) / float(N);
        float m = texture(sTD2DInputs[0], uv).r;
        acc += vec4(m, m * uv.y, m * uv.y * uv.y, m * uv.x);
    }
    fragColor = TDOutputSwizzle(acc / float(N * N));
}
'''
# 頭層遮罩：脖子以下由上往下漸淡（不會有水平切邊）
GLSL_HEAD = '''// uP: x = 下巴高度 py (uv), y = 頭高 h (uv), z = 淡出帶寬(×h)
uniform vec4 uP;
out vec4 fragColor;
void main() {
    float m = texture(sTD2DInputs[0], vUV.st).r;
    float f = smoothstep(uP.x - uP.z * uP.y, uP.x + 0.03 * uP.y, vUV.t);
    fragColor = TDOutputSwizzle(vec4(m * f));
}
'''
# 挖洞遮罩：比頭層小一圈（取周圍最小值＝侵蝕）、只挖下巴以上 → 探出的頭永遠蓋得住洞的邊
GLSL_HOLE = '''// uH: x = 下巴 py, y = 頭高 h, z = 開關(0..1), w = 侵蝕半徑 px
uniform vec4 uH;
out vec4 fragColor;
void main() {
    vec2 px = uTD2DInfos[0].res.xy * uH.w;
    float m = texture(sTD2DInputs[0], vUV.st).r;
    for (int k = 0; k < 8; k++) {
        float t = 6.2831853 * float(k) / 8.0;
        m = min(m, texture(sTD2DInputs[0], vUV.st + vec2(cos(t), sin(t)) * px).r);
    }
    float f = smoothstep(uH.x + 0.02 * uH.y, uH.x + 0.16 * uH.y, vUV.t);
    float o = m * f * clamp(uH.z, 0.0, 1.0);
    fragColor = TDOutputSwizzle(vec4(o));
}
'''

DATEXEC = r'''def onTableChange(dat):
    op('csv_bake').module.bake()
'''
PAREXEC = r'''def onPulse(par):
    op('csv_bake').module.reload()
def onValueChange(par, prev):
    if par.name == 'Csvfile':
        op('csv_bake').module.reload()
'''

NOTES = [
    ('note_pic', -0.2, 6.2, 0, 0.6, 'in', '① 肖像放進畫框（最底層）',
     'port_in 拿 Portrait 參數指的肖像 → port_fit 裁成「框內大小」（Framew×Frameh，填滿不變形）。\n'
     'frame_rect：黑底 + 比肖像大一圈的古銅色矩形 ＝ 畫框線（Framethick 粗）。pic_over：肖像疊進框裡。\n'
     'hole：待機時把「頭原本的位置」換成乾淨背景（Cleanbg），頭探出去後不會看到兩顆頭。\n'
     'bars：上下黑邊（Border px）。base：最底層完成。dim：頭探出時背景微暗（Dim），前後景拉開。'),
    ('note_mask', -0.2, 6.2, 1.4, 2.6, 'mask', '② 用遮罩把「頭」切出來',
     'mask_in 拿 Headmask（預設 spout_engine，AI 每格送來的頭部遮罩在 alpha）。Maskflip：遮罩上下顛倒時打開。\n'
     'mask_alpha（Channel Mix）：把 alpha 複製到 RGBA 四個通道 → mask_lv 把邊緣收乾淨 → mask_fit 跟肖像用同一種裁法。\n'
     'head_mul：肖像 × 遮罩 ＝ 只剩頭。window：框內「看得到」的範圍（idle=0 時頭不會畫到黑邊上）。\n'
     'mask_gate：遮罩 × gate，給 ① 的 hole 用。'),
    ('note_anim', -0.2, 7.2, 3.4, 5.6, 'anim', '③ LFO 版動畫（Mode = lfo）',
     'gate：有沒有在待機。idle 超過 0.9 → 1；有人來 idle 一掉 → 約 0.6 秒內歸 0（最後吸到剛好 0 ＝ 完全對齊）。\n'
     'pop：方波（Speed 控快慢，約 16 秒一輪）→ 兩次 Lag 變成「慢慢探出→停住→縮回一點→停住」。\n'
     'sway / tilt：很慢的平滑雜訊 → 左右張望、歪頭。breath：慢正弦 → 呼吸時頭微微放大。\n'
     'anim ＝ 以上 × gate。pose_lfo 把它換成 px：放大 s、位移 dx/dy、旋轉 rot、陰影量 sh。'),
    ('note_csv', -0.2, 7.2, 6.4, 7.6, 'csv', '④ CSV 劇本版（Mode = csv，Gemini 50 秒孤獨探頭）',
     'csv_src 讀 Csvfile → csv_bake（只在換檔/改表時跑一次）把關鍵影格照 ease 曲線烘成每 0.05 秒一列 → csv_baked。\n'
     'csv_curve（DAT to CHOP）＝ 整段劇本。csv_clock（Speed CHOP）0→1 循環，沒在待機時歸 0 → 回待機從 t=0 重播。\n'
     'csv_lookup 依 clock 查出現在的值（有內插）。pose_csv：head_scale/dx/dy × gate（dx/dy × Csvpx 換成 px）。\n'
     'attract_c：c_pitch c_yaw c_roll c_lip c_eye × idle → 給 motion（還沒接）。pose：依 Mode 選 lfo 或 csv。'),
    ('note_out', 6.8, 10.2, 0, 2.6, 'out', '⑤ 疊合輸出（1280×800）',
     'shadow：頭變黑 → 模糊 → 往右下偏 (+10, −14) px，疊在畫框上（Shadow 控濃淡）。\n'
     'head_over：最上層畫「頭」，照 pose 放大 / 位移 / 歪頭。\n'
     '頭可以超出框、蓋住上下黑邊 → 破框錯覺。out1 ＝ 成品。'),
]


def _sp(o, name, v):
    """設參數；字串以 '=' 開頭 → 當 expression。"""
    try:
        p = getattr(o.par, name)
    except Exception:
        print('popout: no par', o.name, name)
        return
    try:
        if isinstance(v, str) and v.startswith('='):
            p.expr = v[1:]
            p.mode = td.ParMode.EXPRESSION
        else:
            p.val = v
    except Exception as ex:
        print('popout set', o.name, name, ex)


def _fl(pg, name, label, default, lo, hi):
    p = pg.appendFloat(name, label=label)[0]
    p.default = default; p.val = default; p.normMin = lo; p.normMax = hi
    return p


def _pars(C):
    pg = C.appendCustomPage('破框')
    p = pg.appendToggle('Enable', label='開啟破框動畫')[0]; p.default = True; p.val = True
    _fl(pg, 'Active', '可探頭(1)＝AI 正常；0＝頭不出框', 1, 0, 1)    # 主 build 接 compose/state eng_ok：遮罩過期時不挖洞
    p = pg.appendMenu('Mode', label='動畫來源')[0]
    p.menuNames = ['lfo', 'csv']; p.menuLabels = ['LFO 自動', 'CSV 劇本(50秒)']; p.default = 'lfo'; p.val = 'lfo'
    # Gemini 建議：含框線 560×610、上下黑邊 95 → 框內 528×578（16 px 框線）
    _fl(pg, 'Framew', '畫框寬（佔畫面比例）', 0.4125, 0.1, 1.0)
    _fl(pg, 'Frameh', '畫框高（佔畫面比例）', 0.7225, 0.1, 1.0)
    _fl(pg, 'Framethick', '框線粗細(px)', 16, 0, 40)
    _fl(pg, 'Border', '上下黑邊寬(px)', 95, 0, 300)
    # 12/03：探出量改成「自動量頭的位置」→ 放大到頭頂超出外框 Headover px（Gemini 建議 48–78）
    _fl(pg, 'Headover', '頭頂超出畫框 px(自動)', 62, 0, 150)
    _fl(pg, 'Headscale', '頭最大放大倍率(LFO)', 1.5, 1.0, 1.8)
    _fl(pg, 'Headdx', '頭左右張望 px(LFO)', 10, -100, 100)
    _fl(pg, 'Headdy', '放大不夠時最多再往上移 px', 30, 0, 200)
    _fl(pg, 'Neckfade', '脖子淡出帶(×頭高)', 0.22, 0.02, 0.6)
    _fl(pg, 'Erode', '挖洞內縮 px', 6, 0, 20)
    _fl(pg, 'Maskmin', 'AI 遮罩最大值低於→用備援', 0.25, 0, 1)
    _fl(pg, 'Shadow', '陰影濃度', 0.45, 0, 1)
    _fl(pg, 'Dim', '探頭時背景變暗', 0.16, 0, 0.6)
    _fl(pg, 'Speed', '動畫速度(1＝正常)', 1.0, 0.1, 3.0)

    pg = C.appendCustomPage('CSV劇本')
    p = pg.appendFile('Csvfile', label='劇本 CSV')[0]; p.default = CSV_DEFAULT; p.val = CSV_DEFAULT
    pg.appendPulse('Reloadcsv', label='重新讀取 CSV')
    _fl(pg, 'Csvpx', 'head_dx/dy 1.0 ＝ 幾 px', 800, 100, 1600)
    p = _fl(pg, 'Csvlen', '劇本長度(秒,自動)', 50, 1, 600); p.readOnly = True
    p = pg.appendStr('Csvstatus', label='狀態')[0]; p.readOnly = True

    pg = C.appendCustomPage('輸入')
    p = pg.appendTOP('Portrait', label='肖像 TOP')[0]; p.default = '/project1/compose/out1'; p.val = p.default
    p = pg.appendTOP('Headmask', label='頭部遮罩 TOP(用 alpha)')[0]; p.default = '/project1/spout_engine'; p.val = p.default
    p = pg.appendToggle('Maskflip', label='遮罩上下翻轉')[0]; p.default = False; p.val = False
    p = pg.appendTOP('Fallbackmask', label='備援頭部遮罩 TOP(用 r)')[0]
    p.default = '/project1/compose/prep_fill'; p.val = p.default
    p = pg.appendToggle('Forcefallback', label='強制用備援遮罩')[0]; p.default = False; p.val = False
    p = pg.appendTOP('Cleanbg', label='乾淨背景 TOP(可空)')[0]
    p.default = '/project1/compose/prep_clean_bg'; p.val = p.default
    p = pg.appendCHOP('Idlechop', label='待機 CHOP(頻道 idle)')[0]; p.default = '/project1/gallery/idle'; p.val = p.default


def _notes(C):
    for (n, c0, c1, r0, r1, col, title, body) in NOTES:
        try:
            a = C.create(td.annotateCOMP, n)
            a.nodeX, a.nodeY = int(c0 * GX) - 40, int(-r1 * GY) - 90
            a.nodeWidth = int((c1 - c0) * GX) + 120
            a.nodeHeight = int((r1 - r0) * GY) + 190
            _sp(a, 'Mode', 'annotate')
            _sp(a, 'Titletext', title)
            _sp(a, 'Bodytext', body)
            for pn, v in zip(('Backcolorr', 'Backcolorg', 'Backcolorb'), BG[col]):
                _sp(a, pn, v)
            _sp(a, 'Backcoloralpha', 0.35)
            _sp(a, 'Bodyfontsize', 11)
            a.tags.add('lp_note')
        except Exception as e:
            print('popout note', n, e)


def _consts(o, items):
    """Constant CHOP：items = [(名字, 值或 '=expr'), ...]"""
    o.seq.const.numBlocks = len(items)
    for i, (n, v) in enumerate(items):
        _sp(o, 'const%dname' % i, n)
        _sp(o, 'const%dvalue' % i, v)


def build(parent, name='popout'):
    old = parent.op(name)
    if old is not None:
        old.destroy()
    C = parent.create(td.baseCOMP, name)
    C.color = (0.55, 0.40, 0.25)
    C.comment = '破框待機模式：idle 時頭探出畫框（pop-out 錯覺）'
    _pars(C)

    def mk(t, n, col, row, **kw):
        o = C.create(getattr(td, t), n)
        o.nodeX, o.nodeY = int(col * GX), int(-row * GY)
        for k, v in kw.items():
            _sp(o, k, v)
        return o

    def wire(o, *srcs):
        for i, s in enumerate(srcs):
            o.inputConnectors[i].connect(s)

    fitkw = dict(fit='fitoutside', outputresolution='custom', resolutionw='=' + FW, resolutionh='=' + FH)

    # ---------------- ③ gate + LFO 動畫 CHOP（先建，TOP 的 expression 要讀 gate / pose）
    r = 3.6
    ii = mk('selectCHOP', 'idle_in', 0, r, channames='idle')
    # 直接引用參數（TD 會追蹤相依）；舊寫法 .eval().path 在 Idlechop 還沒設好時先 cook 過一次，之後就卡在沒有頻道
    _sp(ii, 'chops', "=parent().par.Idlechop")
    # idle 0.9→1 映射到 0→1（×20），Enable 關掉 = 永遠 0
    gt = mk('mathCHOP', 'gate_th', 1, r, preoff=-0.9, gain='=20 * parent().par.Enable * parent().par.Active')
    wire(gt, ii)
    gc = mk('limitCHOP', 'gate_clamp', 2, r, type='clamp', min=0, max=1); wire(gc, gt)
    # 出來慢（lag1 1.2 秒）、縮回快（lag2 0.3 秒 → 約 0.6 秒到 95%）
    gl = mk('lagCHOP', 'gate_lag', 3, r, lagunit='seconds', lag1=1.2, lag2=0.3); wire(gl, gc)
    # Lag 永遠到不了 0 → 減 0.01 再放大、夾 0..1 → 尾巴「吸」到剛好 0，頭才會和肖像逐像素對齊
    gs = mk('mathCHOP', 'gate_snap', 4, r, preoff=-0.01, gain=1 / 0.99, renamefrom='idle', renameto='gate'); wire(gs, gl)
    gs2 = mk('limitCHOP', 'gate_snap_clamp', 5, r, type='clamp', min=0, max=1); wire(gs2, gs)
    gn = mk('nullCHOP', 'gate', 6, r); wire(gn, gs2)

    r = 4.6
    pw = mk('lfoCHOP', 'pop_wave', 0, r, wavetype='square', amp=0.4, offset=0.6, timeslice=True, channelname='pop',
            frequency='=parent().par.Speed / 16.0')
    pe1 = mk('lagCHOP', 'pop_ease1', 1, r, lagunit='seconds', lag1=1.0, lag2=1.0); wire(pe1, pw)
    pe2 = mk('lagCHOP', 'pop_ease2', 2, r, lagunit='seconds', lag1=0.7, lag2=0.7); wire(pe2, pe1)
    sw = mk('noiseCHOP', 'sway', 0, r + 0.6, type='hermite', timeslice=True, channelname='sway', seed=5,
            periodunit='seconds', amp=1, period='=9.0 / max(parent().par.Speed, 0.05)')
    tl = mk('noiseCHOP', 'tilt', 1, r + 0.6, type='hermite', timeslice=True, channelname='tilt', seed=11,
            periodunit='seconds', amp=1, period='=11.0 / max(parent().par.Speed, 0.05)')
    br = mk('lfoCHOP', 'breath', 2, r + 0.6, wavetype='sin', amp=1, timeslice=True, channelname='breath',
            frequency='=parent().par.Speed / 5.0')
    mg = mk('mergeCHOP', 'anim_merge', 3, r)
    for o in (pe2, sw, tl, br):
        mg.inputConnectors[len(mg.inputs)].connect(o)
    ag = mk('mathCHOP', 'anim_gate', 4, r, gain='=' + GATE); wire(ag, mg)
    an = mk('nullCHOP', 'anim', 5, r); wire(an, ag)
    pl = mk('constantCHOP', 'pose_lfo', 6, r)
    # 放大倍率 / 上移量由 mask_auto 依「這張畫頭的位置」自動算（頭頂剛好超出外框 Headover px）
    _consts(pl, [('s', "=(%s - 1) * %s + 0.012 * %s" % (MA % 's', A % 'pop', A % 'breath')),
                 ('dx', '=parent().par.Headdx * ' + A % 'sway'),
                 ('dy', '=%s * %s' % (MA % 'dy', A % 'pop')),
                 ('rot', '=2.0 * ' + A % 'tilt'),
                 ('sh', '=' + A % 'pop')])

    # ---------------- ④ CSV 劇本
    r = 6.4
    cs = mk('tableDAT', 'csv_src', 0, r, defaultreadencoding='utf8')
    cb = mk('tableDAT', 'csv_baked', 1, r)
    ck = mk('textDAT', 'csv_bake', 0, r - 0.6); ck.text = BAKE
    cx = mk('datexecuteDAT', 'csv_exec', 1, r - 0.6); cx.text = DATEXEC
    _sp(cx, 'dat', cs.name); _sp(cx, 'tablechange', True)
    for pn in ('rowchange', 'colchange', 'cellchange', 'sizechange'):
        _sp(cx, pn, False)
    px = mk('parameterexecuteDAT', 'csv_par', 2, r - 0.6); px.text = PAREXEC
    _sp(px, 'op', C.path); _sp(px, 'pars', 'Reloadcsv Csvfile'); _sp(px, 'valuechange', True); _sp(px, 'onpulse', True)
    cc = mk('dattoCHOP', 'csv_curve', 2, r, output='chanpercol', firstrow='names', firstcolumn='values')
    _sp(cc, 'dat', cb.name)
    cr = mk('constantCHOP', 'csv_rate', 0, r + 0.6)
    _consts(cr, [('t', '=parent().par.Speed / max(parent().par.Csvlen, 1)')])
    # Speed CHOP：每秒加 rate → 0..1 循環；沒在待機（gate=0）時一直重設成 0 → 回到待機從劇本 t=0 開始
    cl = mk('speedCHOP', 'csv_clock', 1, r + 0.6, limittype='loop', min=0, max=1, resetcondition='on',
            timeslice=True)
    _sp(cl, 'reset', "=%s <= 0" % GATE)
    wire(cl, cr)
    lk = mk('lookupCHOP', 'csv_lookup', 3, r, index1=0, index2=1, cyclic='no', chanmatch='onetomany', interp=True)
    wire(lk, cl, cc)
    pc = mk('constantCHOP', 'pose_csv', 4, r)
    _consts(pc, [('s', '=(%s - 1) * %s' % (L % 'head_scale', GATE)),
                 ('dx', '=%s * parent().par.Csvpx * %s' % (L % 'head_dx', GATE)),
                 ('dy', '=%s * parent().par.Csvpx * %s' % (L % 'head_dy', GATE)),
                 ('rot', 0),
                 ('sh', '=min(1, max(0, (%s - 1) / 0.15)) * %s' % (L % 'head_scale', GATE))])
    sc = mk('selectCHOP', 'attract_sel', 4, r + 0.6, channames='tc_pitch tc_yaw tc_roll tc_lip tc_eye',
            renamefrom='tc_*', renameto='c_*')
    wire(sc, lk)
    am = mk('mathCHOP', 'attract_idle', 5, r + 0.6, gain="=op('idle_in')['idle']"); wire(am, sc)
    ao = mk('nullCHOP', 'attract_c', 6, r + 0.6); wire(ao, am)
    ps = mk('switchCHOP', 'pose', 6, r - 1.0, index='=parent().par.Mode.menuIndex')
    wire(ps, pl, pc)

    # ---------------- ② 頭部遮罩（frame 解析度，約 528×578）
    def glsl(n, col, row, code, vecs=(), res=None):
        g = mk('glslTOP', n, col, row)
        d = C.create(td.textDAT, n + '_pixel'); d.text = code
        d.nodeX, d.nodeY = g.nodeX, g.nodeY - 70; d.viewer = False
        g.par.pixeldat = d.name
        g.seq.vec.numBlocks = max(1, len(vecs))
        for i, (un, ex) in enumerate(vecs):
            _sp(g, 'vec%dname' % i, un)
            for c_, e in zip('xyzw', ex):
                _sp(g, 'vec%dvalue%s' % (i, c_), e if isinstance(e, (int, float)) else '=' + e)
        if res:
            _sp(g, 'outputresolution', 'custom'); _sp(g, 'resolutionw', res[0]); _sp(g, 'resolutionh', res[1])
            _sp(g, 'format', 'rgba32float')
        return g

    r = 1.4
    mi = mk('selectTOP', 'mask_in', 0, r, top='=parent().par.Headmask')
    mf = mk('flipTOP', 'mask_flip', 1, r, flipy='=parent().par.Maskflip'); wire(mf, mi)
    mft = mk('fitTOP', 'mask_fit', 2, r, **fitkw); wire(mft, mf)      # 先縮到框內大小再處理（省 GPU）
    ma = mk('channelmixTOP', 'mask_alpha', 3, r)
    for ch in ('red', 'green', 'blue', 'alpha'):
        for k in range(1, 5):
            _sp(ma, '%s%d' % (ch, k), 1.0 if k == 4 else 0.0)     # 四個輸出通道都 = 輸入 alpha
    wire(ma, mft)
    fbi = mk('selectTOP', 'fb_in', 0, r + 0.6, top='=parent().par.Fallbackmask')
    fbf = mk('fitTOP', 'fb_fit', 1, r + 0.6, **fitkw); wire(fbf, fbi)
    ast = glsl('mask_astat', 3, r + 0.6, GLSL_ASTAT, res=(1, 1)); wire(ast, ma)
    asc = mk('toptoCHOP', 'astat', 3, r + 1.2); _sp(asc, 'top', ast.name)
    # 用備援：AI 遮罩最大值太低（像 Pearl 那樣很淡/空）、或平均 > 0.9（引擎遮罩失敗時送全白）、或強制
    use_fb = ("1 if (parent().par.Forcefallback or float(op('astat')['r']) < parent().par.Maskmin "
              "or float(op('astat')['g']) > 0.9) else 0")
    mx = glsl('mask_mix', 4, r, GLSL_MIX, [('uA', ("float(op('astat')['r'])", use_fb, 0.12, 0.6))]); wire(mx, ma, fbf)
    mom = glsl('mask_mom', 4, r + 0.6, GLSL_MOM, res=(1, 1)); wire(mom, mx)
    msc = mk('toptoCHOP', 'mstat', 4, r + 1.2); _sp(msc, 'top', mom.name)
    # 頭的範圍（uv，下＝0 上＝1）：重心 ± 1.8σ ≈ 頭頂 / 底；下巴 ≈ 底往上 15%
    m0 = "max(float(op('mstat')['r']), 1e-4)"
    cy = "(float(op('mstat')['g']) / %s)" % m0
    sd = "(max(float(op('mstat')['b']) / %s - %s ** 2, 1e-4) ** 0.5)" % (m0, cy)
    geo = mk('constantCHOP', 'mask_geo', 5, r + 1.2)
    _consts(geo, [('cx', "=float(op('mstat')['a']) / %s" % m0),
                  ('top', '=min(1.0, %s + 1.8 * %s)' % (cy, sd)),
                  ('bot', '=max(0.0, %s - 1.8 * %s)' % (cy, sd)),
                  ('usefb', '=' + use_fb)])
    G = "float(op('mask_geo')['%s'])"
    py = "(%s + 0.15 * (%s - %s))" % (G % 'bot', G % 'top', G % 'bot')
    vt = "(1 + (parent().par.Framethick + parent().par.Headover) / max(%s, 1))" % FH
    sfull = "min(parent().par.Headscale, max(1.0, (%s - %s) / max(%s - %s, 0.05)))" % (vt, py, G % 'top', py)
    mau = mk('constantCHOP', 'mask_auto', 6, r + 1.2)
    _consts(mau, [('px', '=' + G % 'cx'), ('py', '=' + py),
                  ('h', '=max(0.05, %s - %s)' % (G % 'top', G % 'bot')),
                  ('s', '=' + sfull),
                  ('dy', '=min(parent().par.Headdy, max(0.0, (%s - (%s + %s * (%s - %s))) * %s))'
                   % (vt, py, sfull, G % 'top', py, FH))])
    mh = glsl('mask_head', 5, r, GLSL_HEAD, [('uP', (MA % 'py', MA % 'h', 'parent().par.Neckfade', 0))])
    wire(mh, mx)
    # 框內「看得到」的範圍：上下黑邊蓋到框時，idle=0 的頭不能畫到黑邊上；idle=1 時整顆頭都放出來
    wd = mk('rectangleTOP', 'window', 5, r + 0.6, outputresolution='custom', resolutionw='=' + FW, resolutionh='=' + FH,
            sizeunit='pixels', sizex='=' + FW, sizey='=min(%s, %d - 2 * parent().par.Border)' % (FH, OH),
            fillcolorr=1, fillcolorg=1, fillcolorb=1, fillalpha=1,
            bgcolorr='=' + GATE, bgcolorg='=' + GATE, bgcolorb='=' + GATE, bgalpha='=' + GATE, antialias=False)
    hm = mk('multiplyTOP', 'head_mul', 6, r)            # 肖像 × 遮罩 = 頭（premultiplied）
    hw = mk('multiplyTOP', 'head_win', 7, r)
    # 挖洞：gate 一離開 0 就整個開（頭層這時幾乎在原位，蓋得住）→ 不會有半透明的第二顆頭（鬼影）
    mgt = glsl('mask_hole', 6, r + 0.6, GLSL_HOLE,
               [('uH', (MA % 'py', MA % 'h', 'min(1.0, %s * 25.0)' % GATE, 'parent().par.Erode'))])
    wire(mgt, mx)
    ml = mh   # 舊名相容（mask_lv 已拿掉）

    # ---------------- ① 肖像放進畫框
    r = 0
    pi = mk('selectTOP', 'port_in', 0, r, top='=parent().par.Portrait')
    pf = mk('fitTOP', 'port_fit', 1, r, **fitkw); wire(pf, pi)
    ci = mk('selectTOP', 'clean_in', 0, r + 0.6,
            top='=parent().par.Cleanbg.eval() or parent().par.Portrait.eval()')
    cf = mk('fitTOP', 'clean_fit', 1, r + 0.6, **fitkw); wire(cf, ci)
    # matte：遮罩白（頭）的地方用乾淨背景，其他用肖像；idle=0 時 mask_gate 全黑 → 就是原肖像
    ho = mk('matteTOP', 'hole', 2, r, mattechannel='alpha'); wire(ho, cf, pf, mgt)
    fr = mk('rectangleTOP', 'frame_rect', 3, r, outputresolution='custom', resolutionw=OW, resolutionh=OH,
            sizeunit='pixels', sizex='=%s + 2 * parent().par.Framethick' % FW,
            sizey='=%s + 2 * parent().par.Framethick' % FH,
            fillcolorr=0.541, fillcolorg=0.427, fillcolorb=0.231, fillalpha=1,      # 暗古銅 #8A6D3B（投影不溢光）
            bgcolorr=0, bgcolorg=0, bgcolorb=0, bgalpha=1)
    po = mk('overTOP', 'pic_over', 4, r, size='input2', prefit='nativeres'); wire(po, ho, fr)
    bs = mk('rectangleTOP', 'bars', 4, r + 0.6, outputresolution='custom', resolutionw=OW, resolutionh=OH,
            sizeunit='pixels', sizex=OW, sizey='=max(0, %d - 2 * parent().par.Border)' % OH,
            fillcolorr=0, fillcolorg=0, fillcolorb=0, fillalpha=0,
            bgcolorr=0, bgcolorg=0, bgcolorb=0, bgalpha=1, antialias=False)
    ba = mk('overTOP', 'base', 5, r, size='input2', prefit='nativeres'); wire(ba, bs, po)
    dm = mk('levelTOP', 'dim', 6, r, brightness1='=1 - parent().par.Dim * ' + POSE % 'sh'); wire(dm, ba)

    wire(hm, pf, ml)
    wire(hw, hm, wd)

    # ---------------- ⑤ 疊合輸出
    # over 的 transform 作用在 input1（頭，frame 大小）；pivot 0.5/0.62 ≈ 下巴附近 → 放大時頭往上長、不離開脖子
    xf = dict(tunit='pixels', punit='fraction', px='=' + MA % 'px', py='=' + MA % 'py',
              sx='=1 + ' + POSE % 's', sy='=1 + ' + POSE % 's', r='=' + POSE % 'rot')
    sl = mk('levelTOP', 'shadow_lv', 7, 1.4, brightness1=0, opacity='=parent().par.Shadow * ' + POSE % 'sh')
    wire(sl, hw)
    sb = mk('blurTOP', 'shadow_blur', 8, 1.4, type='gaussian', size=20, extend='zero'); wire(sb, sl)
    so = mk('overTOP', 'shadow_over', 8, 0, size='input2', prefit='nativeres', extend='zero', **xf)
    _sp(so, 'tx', '=%s + 10 * %s' % (POSE % 'dx', POSE % 'sh'))
    _sp(so, 'ty', '=%s - 14 * %s' % (POSE % 'dy', POSE % 'sh'))
    wire(so, sb, dm)
    hov = mk('overTOP', 'head_over', 9, 0, size='input2', prefit='nativeres', extend='zero', **xf)
    _sp(hov, 'tx', '=' + POSE % 'dx')
    _sp(hov, 'ty', '=' + POSE % 'dy')
    wire(hov, hw, so)
    o1 = mk('outTOP', 'out1', 10, 0); wire(o1, hov)

    for o, k in ((pi, 'in'), (pf, 'in'), (ci, 'in'), (cf, 'in'), (ho, 'in'), (fr, 'in'), (po, 'in'), (bs, 'in'),
                 (ba, 'in'), (dm, 'in'), (mi, 'mask'), (mf, 'mask'), (ma, 'mask'), (ml, 'mask'), (mft, 'mask'),
                 (wd, 'mask'), (hm, 'mask'), (hw, 'mask'), (mgt, 'mask'), (sl, 'out'), (sb, 'out'), (so, 'out'),
                 (hov, 'out'), (o1, 'out'), (ii, 'anim'), (gt, 'anim'), (gc, 'anim'), (gl, 'anim'), (gs, 'anim'),
                 (gs2, 'anim'), (gn, 'out'), (pw, 'anim'), (pe1, 'anim'), (pe2, 'anim'), (sw, 'anim'), (tl, 'anim'),
                 (br, 'anim'), (mg, 'anim'), (ag, 'anim'), (an, 'anim'), (pl, 'anim'), (cs, 'csv'), (cb, 'csv'),
                 (ck, 'csv'), (cx, 'csv'), (px, 'csv'), (cc, 'csv'), (cr, 'csv'), (cl, 'csv'), (lk, 'csv'),
                 (pc, 'csv'), (sc, 'csv'), (am, 'csv'), (ao, 'out'), (ps, 'out')):
        o.color = BG[k]
    _notes(C)
    try:
        C.par.opviewer = './out1'
    except Exception:
        pass
    # 讀 CSV（tableDAT 的 file + 讀檔脈衝），2 格後烘焙
    try:
        cs.par.file = C.par.Csvfile.eval()
        cs.par.loadonstart = True
        cs.par.loadonstartpulse.pulse()
    except Exception as ex:
        print('popout csv load', ex)
    # 馬上烘焙一次（存檔前就要有表；開檔時 tableDAT 讀檔不會觸發 onTableChange，表會沿用存檔裡的）
    try:
        ck.module.bake()
    except Exception as ex:
        print('popout bake', ex)
    if C.op('csv_baked').numRows < 2:
        td.run("op(args[0]).module.bake()", ck.path, delayFrames=2)
    return C
