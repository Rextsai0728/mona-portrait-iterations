# compose_build.py — v8 節點版 LivePortrait：compose COMP（Agent B）［Claude 網頁版審查修正 12-03，標 [CW]］
# 用法（在 TD 裡）：mod = 匯入此檔；mod.build(op('/project1')) → 回傳 /project1/compose
# 做的事（照 v7 flp_bgsep.compose + flp_post，改成 TOP 節點）：
#   輸入（引擎畫面 + 照片前處理 PNG）→ 遮罩 m=(A+(1-A)*fill*Bgfill)*zone → 羽化 → Matte 合成
#   → 後製（頭部銳化 + 亮度/對比/飽和）→ 展場特效（Fxmode）→ UI 狀態字 → out1
# 沒有引擎 / 沒有 PNG / 沒有 osc_raw / 沒有 motion 時都不報錯：自動退回「照片靜態」或「等待 AI」畫面。
try:
    from td import *  # noqa: F401,F403  (在 TD 外 import 不會壞)
except Exception:
    pass
import td

DEFAULT_ENGINE = '/project1/spout_engine'
DEFAULT_PREP = 'C:/td_envs/flp_tmp/lp_prep'
FONT = 'Microsoft JhengHei'

# ---------------------------------------------------------------- 大腦（logic 模組，每格由 tick 呼叫）
LOGIC = r'''# 大腦（Python 模組）：每一格由 tick 呼叫 tick(compose)。只做「判斷」，畫面運算全部在 TOP 節點。
# 1. 看引擎在不在（/project1/osc_raw 的 eng_state / eng_frame），決定畫面來源：等待畫面 / 照片 / AI 畫面
# 2. eng_photo_ver 變了（或按 Reloadprep）→ 重新讀 lp_prep 的 4 張 PNG
# 3. 算輸出解析度 W,H（跟引擎畫面一樣；沒引擎用照片；都沒有用 687x1024）→ 寫進 state CHOP
# 4. 產生下方狀態字（引擎狀態翻成白話 + 校正提示）
# 5. 算特效用的臉部訊號（still 靜止程度、wake 甦醒程度）→ 寫進 fx_ctrl CHOP
import os
import td

S = {}
FILES = ('photo', 'clean_bg', 'zone', 'fill')
STATE_TXT = {0: 'AI 模型載入中…請稍等', 1: '等待攝影機…（請開啟 OBS 虛擬攝影機）',
             2: '找不到臉，請看向鏡頭', 3: '', 4: 'AI 發生錯誤，請通知工作人員', 5: '等待照片載入…'}
STATE_CH = ('W', 'H', 'src', 'bgsep', 'sharp', 'masksharp', 'has_text', 'eng_ok')
FX_CH = ('face', 'mouth', 'brow', 'still', 'wake')


def _chan(o, name, default=0.0):
    if o is None:
        return default
    try:
        c = o.chan(name)
        return default if c is None else float(c.eval())
    except Exception:
        return default


def _setpar(o, name, v):
    p = getattr(o.par, name)
    if p.eval() != v:
        p.val = v


def _setconst(chop, names, vals):
    for i, (n, v) in enumerate(zip(names, vals)):
        p = getattr(chop.par, 'const%dvalue' % i)
        if abs(p.eval() - v) > 1e-4:
            p.val = v


def _st(comp):
    return S.setdefault(comp.path, dict(ver=None, files=None, n=0, frame=None, frame_t=-99.0, t=None,
                                        prev=None, act=0.0, still=1.0, wake=0.0))


def reload(comp):
    """重新讀 4 張前處理 PNG（Reloadprep 脈衝 / eng_photo_ver 變了）"""
    s = _st(comp)
    s['files'] = None
    _check_files(comp, s)
    for f in FILES:
        o = comp.op('prep_' + f)
        if o is not None and s['files'] and s['files'][FILES.index(f)]:
            o.par.reloadpulse.pulse()


def force(comp):
    _st(comp)['files'] = None


def _png_size(path):
    # 直接讀 PNG 檔頭拿寬高（不去碰 moviefilein TOP，避免它載入中被 Python 逼著 cook）
    try:
        with open(path, 'rb') as fh:
            h = fh.read(24)
        if h[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]):
            return int.from_bytes(h[16:20], 'big'), int.from_bytes(h[20:24], 'big')
    except Exception:
        pass
    return None


def _check_files(comp, s):
    d = str(comp.par.Prepdir.eval()).strip().replace(chr(92), '/').rstrip('/')
    ex = tuple(bool(d) and os.path.isfile(d + '/' + f + '.png') for f in FILES)
    s['psize'] = _png_size(d + '/photo.png') if ex[0] else None
    # 檔案在才填檔名；不在就留空（而且不在的檔不會被 cook → 不會跳警告）
    if ex != s['files']:
        s['files'] = ex
        for f, e in zip(FILES, ex):
            _setpar(comp.op('prep_' + f), 'file', (d + '/' + f + '.png') if e else '')


def tick(comp):
    s = _st(comp)
    s['n'] += 1
    t = td.absTime.seconds
    dt = 1.0 / 60 if s['t'] is None else min(max(t - s['t'], 0.0), 0.2)
    s['t'] = t
    osc = comp.op('/project1/osc_raw')
    state = int(round(_chan(osc, 'eng_state', -1))) if osc is not None else -1
    frame = _chan(osc, 'eng_frame', 0.0)
    if frame != s['frame']:
        s['frame'], s['frame_t'] = frame, t
    fresh = (t - s['frame_t']) < 3.0

    # --- 照片前處理 PNG：版本變了就 reload；每 30 格檢查一次檔案在不在
    ver = _chan(osc, 'eng_photo_ver', None) if osc is not None else None
    if ver is not None and ver != s['ver']:
        first = s['ver'] is None
        s['ver'] = ver
        if not first:
            reload(comp)
        else:
            s['files'] = None
    if s['files'] is None or s['n'] % 30 == 0:
        _check_files(comp, s)
    photo_ok, prep_ok = s['files'][0], all(s['files'])

    # --- 引擎畫面
    ep = str(comp.par.Enginetop.eval()).strip()
    eng = comp.op(ep) if ep else None
    if eng is not None and (not eng.isTOP or eng.path.startswith(comp.path + '/')):
        eng = None
    _setpar(comp.op('eng_in'), 'top', eng.path if eng is not None else comp.op('eng_fallback').path)
    eng_ok = eng is not None and osc is not None and state in (2, 3) and eng.width >= 64

    # --- 輸出解析度
    if eng_ok:
        W, H = eng.width, eng.height
    elif photo_ok and s.get('psize'):
        W, H = s['psize']
    else:
        W, H = 687, 1024
    if max(W, H) > 1280:                       # 非商業版上限 1280
        k = 1280.0 / max(W, H)
        W, H = int(W * k), int(H * k)
    src = 2 if eng_ok else (1 if photo_ok else 0)
    bgsep = 1 if (comp.par.Bgsep.eval() and prep_ok) else 0
    sharp = float(comp.par.Postsharp.eval()) if eng_ok else 0.0

    # --- 狀態字
    lines = []
    # 攝影機警告（引擎 eng_cam：1 凍住 2 全黑）：不管 Showstatus 都顯示，因為這時肖像一定不會動
    # [CW] 拿掉 fresh 條件：fresh 看的是 eng_frame 有沒有在變，但攝影機凍住時通常沒臉 → 引擎不重畫 → eng_frame 不變
    #      → 3 秒後 fresh=False → 警告自己消失（正好在最需要它的時候）。引擎死掉重開時會先送 eng_cam=0，不會卡住。
    camst = int(round(_chan(osc, 'eng_cam', 0.0) or 0)) if osc is not None else 0
    if camst == 1:
        lines.append('【注意】攝影機畫面凍住了：OBS 有沒有按「啟動虛擬攝影機」？或換 engine 的攝影機來源')
    elif camst == 2:
        lines.append('【注意】攝影機是黑畫面：OBS 場景裡有沒有加鏡頭？鏡頭蓋有沒有打開？')
    if comp.par.Showstatus.eval():
        mo = comp.op('/project1/motion')
        cal = ''
        if mo is not None and hasattr(mo.par, 'Calibprompt'):
            cal = str(mo.par.Calibprompt.eval()).strip()
        if cal:
            lines.append(cal)
        if osc is None:
            msg = '等待 AI 啟動中…'
        elif state < 0:
            msg = '等待 AI 連線…'
        elif state == 3 and not fresh:
            msg = 'AI 暫停中…請稍等'
        else:
            msg = STATE_TXT.get(state, '')
        if msg:
            lines.append(msg)
        extra = str(comp.par.Statusextra.eval()).strip()
        if extra:
            lines.append(extra)
    text = '\n'.join(lines)
    _setpar(comp.op('ui_text'), 'text', text)

    _setconst(comp.op('state'), STATE_CH, (W, H, src, bgsep, sharp, 1 if (bgsep and eng_ok) else 0,
                                          1 if text else 0, 1 if eng_ok else 0))

    # --- 特效用臉部訊號（out_norm 不存在 → 用 osc_raw 的 r_face，再沒有就 0）
    mn = comp.op('/project1/motion/out_norm')
    face = _chan(mn, 'face', None) if mn is not None else None
    if face is None:
        face = _chan(osc, 'r_face', 0.0)
    mouth, brow = _chan(mn, 'mouth01'), _chan(mn, 'brow01')
    cur = (mouth, brow, _chan(mn, 'pitch'), _chan(mn, 'yaw'), _chan(mn, 'roll'))
    pv = s['prev']
    motion = 0.0 if pv is None else (abs(cur[0] - pv[0]) + abs(cur[1] - pv[1]) +
                                     (abs(cur[2] - pv[2]) + abs(cur[3] - pv[3]) + abs(cur[4] - pv[4])) / 20.0)
    s['prev'] = cur
    s['act'] += (min(1.0, motion * 10.0) - s['act']) * min(1.0, dt * 5.0)
    target = max(0.0, 1.0 - s['act'] * 4.0) if face > 0.5 else 1.0
    rate = 0.6 if target > s['still'] else 4.0    # 靜下來 → 慢慢出現；一動 → 很快收掉
    s['still'] += (target - s['still']) * min(1.0, dt * rate)
    s['wake'] = min(1.0, max(0.0, s['wake'] + (dt / 2.5 if face > 0.5 else -dt / 6.0)))
    _setconst(comp.op('fx_ctrl'), FX_CH, (face, mouth, brow, s['still'], s['wake']))
'''

TICK = '''# 每一格開始時呼叫大腦 logic.tick()（只做判斷，很便宜）
def onFrameStart(frame):
\top('logic').module.tick(parent())
\treturn
'''

PARCB = '''# 參數改了：Reloadprep（重讀照片 PNG）/ Prepdir / Enginetop
def onValueChange(par, prev):
\top('logic').module.force(parent())
\treturn

def onPulse(par):
\tif par.name == 'Reloadprep':
\t\top('logic').module.reload(parent())
\treturn
'''

# ---------------------------------------------------------------- GLSL（每個特效只有 1 個 pass，很便宜）
GLSL_SHARP = '''// 銳化（unsharp mask）：清晰圖 = 原圖 + 強度 x（原圖 - 模糊圖）
// 只在頭部遮罩裡做（AI 算出來的頭比原畫糊一點），背景裂紋不會被放大
uniform vec4 uP;   // x = 強度 Postsharp, y = 1 用遮罩 / 0 全圖
out vec4 fragColor;
void main() {
    vec4 o = texture(sTD2DInputs[0], vUV.st);
    vec4 b = texture(sTD2DInputs[1], vUV.st);
    float m = mix(1.0, texture(sTD2DInputs[2], vUV.st).r, uP.y);
    vec3 s = o.rgb + uP.x * m * (o.rgb - b.rgb);
    fragColor = TDOutputSwizzle(vec4(clamp(s, 0.0, 1.0), 1.0));
}
'''

GLSL_OIL = '''// 油畫呼吸：臉沒在動的時候，畫面沿著慢慢流動的方向做小小的「筆觸拖曳」+ 呼吸般的位移
// 一動（講話、轉頭）效果就很快收掉，讓 AI 動作看得清楚
uniform vec4 uP;   // x = 強度, y = 靜止程度(0 在動 ~ 1 靜止), z = 時間(秒), w = 臉部保護(0~1)
out vec4 fragColor;
void main() {
    vec2 uv = vUV.st;
    vec4 base = texture(sTD2DInputs[0], uv);
    float k = uP.x * uP.y;
    if (k < 0.002) { fragColor = TDOutputSwizzle(vec4(base.rgb, 1.0)); return; }
    vec2 px = uTD2DInfos[0].res.xy;
    float m = texture(sTD2DInputs[1], uv).r;
    k *= 1.0 - uP.w * m;                                   // 臉上弱一點，五官不會糊
    float t = uP.z;
    float ang = 3.1416 * TDSimplexNoise(vec3(uv * 2.2, t * 0.035));
    vec2 dir = vec2(cos(ang), sin(ang));
    float breath = 0.5 + 0.5 * sin(t * 0.9 + 4.0 * TDSimplexNoise(vec3(uv * 1.5, 7.0)));
    vec2 off = dir * px * 2.0 * breath * k;
    float L = 3.0 * k;
    vec4 acc = vec4(0.0); float ns = 0.0; float ws = 0.0;
    for (int i = -3; i <= 3; i++) {
        float w = 1.0 - abs(float(i)) / 4.0;
        vec2 o = dir * px * float(i) / 3.0;
        acc += w * texture(sTD2DInputs[0], uv + off + o * L);
        ns  += w * TDSimplexNoise(vec3((uv + o * 14.0) * uTD2DInfos[0].res.zw / 2.5, 3.0));  // 筆刷紋路
        ws += w;
    }
    vec3 c = acc.rgb / ws;
    c *= 1.0 + 0.10 * k * (ns / ws);
    fragColor = TDOutputSwizzle(vec4(mix(base.rgb, c, clamp(k * 1.2, 0.0, 1.0)), 1.0));
}
'''

GLSL_FRAME = '''// 畫框暗角：外圈金色畫框 + 框內陰影 + 美術館打燈暗角；有人在看時燈稍微亮起來
uniform vec4 uP;   // x = 強度, y = 臉在不在(0~1), z = 時間, w = 未用
out vec4 fragColor;
void main() {
    vec2 uv = vUV.st;
    vec3 c = texture(sTD2DInputs[0], uv).rgb;
    vec2 res = uTD2DInfos[0].res.zw;
    vec2 p = uv * res;
    float mn = min(res.x, res.y);
    float dl = p.x, dr = res.x - p.x, db = p.y, dt = res.y - p.y;
    float e = min(min(dl, dr), min(db, dt)) / mn;          // 到最近邊的距離（比例）
    float amt = uP.x;
    vec2 q = (uv - vec2(0.5, 0.64)) * vec2(res.x / res.y, 1.0);
    float vig = smoothstep(0.95, 0.15, length(q));
    float lum = mix(mix(0.38, 1.06, vig), 1.0 + 0.04 * vig, 0.25 * uP.y);
    c *= mix(1.0, lum, amt);
    float bw = 0.05;                                       // 畫框寬（短邊的 5%）
    c *= 1.0 - 0.6 * amt * smoothstep(bw + 0.04, bw, e);   // 框內陰影
    if (e < bw && amt > 0.001) {
        float t = e / bw;                                  // 0 外緣 -> 1 內緣
        float prof = 0.55 + 0.3 * sin(t * 3.1416) + 0.12 * cos(t * 3.1416 * 5.0);
        float n = 0.06 * TDSimplexNoise(vec3(p * 0.09, 1.0)) + 0.10 * TDSimplexNoise(vec3(p * 0.012, 2.0));
        float side = (dt <= min(min(dl, dr), db)) ? 1.15 : ((dl <= min(dr, db)) ? 1.0 : ((dr <= db) ? 0.78 : 0.68));
        vec3 gold = vec3(0.80, 0.60, 0.30) * (prof + n) * side;
        gold += vec3(0.28, 0.22, 0.12) * pow(max(0.0, sin(t * 3.1416 * 5.0)), 10.0) * side;   // 細亮線
        float aa = smoothstep(1.0, 1.0 - 2.0 / (bw * mn), t);
        c = mix(c, gold, amt * aa);
    }
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

GLSL_WAKE = '''// 甦醒：沒人時肖像是「沉睡」的灰褐色；臉一出現，顏色從臉部中心像漣漪一樣擴散回來（約 2.5 秒）
uniform vec4 uP;   // x = 強度, y = 甦醒程度(0 灰 ~ 1 彩色), z = 時間, w = 未用
uniform vec4 uC;   // xy = 臉部中心（0~1，左下為 0）
out vec4 fragColor;
void main() {
    vec2 uv = vUV.st;
    vec3 c = texture(sTD2DInputs[0], uv).rgb;
    vec2 res = uTD2DInfos[0].res.zw;
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    vec3 sleep = vec3(l) * vec3(1.05, 0.96, 0.82) * 0.82;          // 灰褐色、暗一點
    float w = smoothstep(0.0, 1.0, uP.y);
    float d = length((uv - uC.xy) * vec2(res.x / res.y, 1.0));
    d += 0.06 * TDSimplexNoise(vec3(uv * 5.0, uP.z * 0.15));         // 不規則的邊緣
    float r = w * 1.6 - 0.15;
    float reveal = smoothstep(r + 0.08, r - 0.08, d);
    float ring = exp(-pow((d - r) / 0.05, 2.0)) * (1.0 - w) * step(0.001, w);
    vec3 col = mix(sleep, c, reveal) + ring * vec3(1.0, 0.8, 0.5) * 0.18;
    fragColor = TDOutputSwizzle(vec4(mix(c, col, uP.x), 1.0));
}
'''

# ---------------------------------------------------------------- 便利貼（annotate）文字
NOTES = {
    'in': ('① 輸入', '左：AI 引擎畫面（Spout）。eng_in 會選參數 Enginetop 指的 TOP；\n'
                    '找不到時改選 eng_fallback（黑色小圖），不會報錯。\n'
                    'Flipy 開＝上下翻轉（Spout 有時會倒過來）。eng_rgb＝只留顏色、alpha 補 1。\n'
                    '右：照片前處理 4 張 PNG（引擎載入照片時寫一次）：\n'
                    'photo 原照片 / clean_bg 頭挖掉補好的背景 / zone 允許變動區 / fill 頭髮補洞權重。\n'
                    '引擎的 eng_photo_ver 一變（或按 Reloadprep）就重新讀。'),
    'mask': ('② 遮罩（哪裡用 AI 的頭）', 'eng_alpha：引擎畫面的 A 通道＝AI 認為「是頭」的地方（白）。\n'
                                     'fill_amt：fill.png × Bgfill（頭髮露出區要不要用 AI 自己的背景）。\n'
                                     'm_screen：A + (1-A)×fill（Screen 疊加剛好就是這條公式）。\n'
                                     'm_zone：再 × zone（只允許脖子以上會動）。\n'
                                     'm_feather：模糊 Feather px，讓接縫柔和。\n'
                                     'mask_use：給銳化/油畫用的遮罩（沒 AI 畫面時改給黑圖）。'),
    'comp': ('③ 合成', 'comp_matte（Matte TOP，看遮罩亮度）：遮罩白→AI 畫面，黑→乾淨背景。\n'
                      'comp_sw：Bgsep 關（或 PNG 不齊）就直接用 AI 畫面。\n'
                      'src_switch 選畫面來源：0 等待畫面 / 1 照片（AI 還沒好）/ 2 AI 合成。\n'
                      'res_fit：統一成輸出解析度（跟引擎一樣，見 state CHOP 的 W,H）。'),
    'post': ('④ 後製', 'post_blur + post_sharp：銳化＝原圖 + 強度×(原圖−模糊)，只銳化頭部（Postsharp）。\n'
                      'post_level：亮度 Brightness / 對比 Contrast。\n'
                      'post_hsv：飽和度 Saturation。'),
    'fx': ('⑤ 特效（Fxmode）', 'fx_switch 依 Fxmode 選一個，只有被選到的那個會運算（省 GPU）。\n'
                            '油畫呼吸：臉不動時，畫面像油彩慢慢流動。\n'
                            '畫框暗角：金色畫框 + 美術館打燈。\n'
                            '甦醒：沒人時灰褐色，有人出現時顏色從臉擴散回來。\n'
                            '每個都只有 1 個 GLSL pass；讀 fx_ctrl CHOP 的 still / wake / face。'),
    'ui': ('⑥ 狀態字', 'ui_text：下方黑底白字（微軟正黑體），內容由大腦 logic 寫入：\n'
                     '引擎狀態翻成白話 + 校正提示（motion 的 Calibprompt）。\n'
                     'ui_switch：沒字時直接跳過，整條不顯示。Showstatus 可整個關掉。'),
    'out': ('⑦ 輸出', 'out1（沒有字）→ /project1/OUT → 投影視窗。\n'
                   'ui_preview（有狀態字/警告）→ /project1/OUT_laptop，只給筆電看。'),
    'ctrl': ('⓪ 大腦（Python 只做判斷）', 'tick 每格呼叫 logic.tick()：判斷引擎在不在、該不該重讀 PNG、\n'
                                       '解析度多少、要顯示什麼字、臉在不在動。\n'
                                       '結果寫進 state（系統狀態）和 fx_ctrl（特效訊號）兩個 CHOP，\n'
                                       '節點用表達式讀它們。par_cb：按 Reloadprep 時重讀照片。'),
}
COLORS = {'in': (0.20, 0.30, 0.42), 'mask': (0.36, 0.28, 0.42), 'comp': (0.22, 0.38, 0.30),
          'post': (0.40, 0.34, 0.20), 'fx': (0.42, 0.24, 0.26), 'ui': (0.25, 0.35, 0.40),
          'out': (0.30, 0.30, 0.30), 'ctrl': (0.28, 0.28, 0.24)}


def _pars(c):
    """自訂參數頁：輸入 / 合成 / 後製 / 特效 / UI"""
    pg = c.appendCustomPage('輸入')
    p = pg.appendStr('Enginetop', label='引擎畫面 TOP')[0]; p.default = DEFAULT_ENGINE; p.val = DEFAULT_ENGINE
    p = pg.appendFolder('Prepdir', label='照片前處理資料夾')[0]; p.default = DEFAULT_PREP; p.val = DEFAULT_PREP
    pg.appendPulse('Reloadprep', label='重讀照片 PNG')

    pg = c.appendCustomPage('合成')
    p = pg.appendToggle('Bgsep', label='去背合成')[0]; p.default = True; p.val = True
    p = pg.appendFloat('Bgfill', label='頭髮補洞')[0]; p.default = 1.0; p.val = 1.0; p.normMin = 0; p.normMax = 1
    p = pg.appendFloat('Feather', label='羽化 px')[0]; p.default = 12; p.val = 12; p.normMin = 0; p.normMax = 40; p.min = 0; p.clampMin = True
    p = pg.appendToggle('Flipy', label='上下翻轉')[0]; p.default = False; p.val = False

    pg = c.appendCustomPage('後製')
    for n, lab, d, hi in (('Postsharp', '銳化', 0.5, 2.0), ('Brightness', '亮度', 1.0, 2.0),
                          ('Contrast', '對比', 1.0, 2.0), ('Saturation', '飽和度', 1.0, 2.0)):
        p = pg.appendFloat(n, label=lab)[0]; p.default = d; p.val = d; p.normMin = 0; p.normMax = hi

    pg = c.appendCustomPage('特效')
    p = pg.appendMenu('Fxmode', label='展場特效')[0]
    p.menuNames = ['none', 'oil', 'frame', 'wake']
    p.menuLabels = ['無', '油畫呼吸', '畫框暗角', '甦醒']
    p.default = 'none'; p.val = 'none'
    p = pg.appendFloat('Fxamount', label='特效強度')[0]; p.default = 1.0; p.val = 1.0; p.normMin = 0; p.normMax = 1
    p = pg.appendFloat('Fxfaceprotect', label='油畫：臉部保護')[0]; p.default = 0.6; p.val = 0.6; p.normMin = 0; p.normMax = 1
    pp = pg.appendXY('Fxcenter', label='甦醒：臉部中心')
    pp[0].default = 0.48; pp[0].val = 0.48; pp[1].default = 0.74; pp[1].val = 0.74

    pg = c.appendCustomPage('UI')
    p = pg.appendToggle('Showstatus', label='顯示狀態字')[0]; p.default = True; p.val = True
    pg.appendStr('Statusextra', label='額外訊息（引擎文字狀態）')


def _const(chop, names):
    chop.seq.const.numBlocks = len(names)
    for i, n in enumerate(names):
        setattr(chop.par, 'const%dname' % i, n)
        setattr(chop.par, 'const%dvalue' % i, 0.0)


def _glsl(c, name, code, vecs):
    g = c.create(glslTOP, name)
    dat = g.par.pixeldat.eval()
    if dat is None:
        dat = c.create(textDAT, name + '_pixel')
        g.par.pixeldat = dat.name
    dat.text = code
    g.seq.vec.numBlocks = len(vecs)
    for i, (uname, exprs) in enumerate(vecs):
        setattr(g.par, 'vec%dname' % i, uname)
        for comp_, e in zip('xyzw', exprs):
            getattr(g.par, 'vec%dvalue%s' % (i, comp_)).expr = e
    return g, dat


def build(parent):
    old = parent.op('compose')
    if old is not None:
        old.destroy()
    c = parent.create(baseCOMP, 'compose')
    c.color = (0.35, 0.25, 0.45)
    _pars(c)
    S = "int(op('state')['%s'].eval())"
    W, H = S % 'W', S % 'H'
    nodes = {}

    def mk(t, name, sec, x, y, **pars):
        o = c.create(t, name)
        o.nodeX, o.nodeY = x, y
        for k, v in pars.items():
            if isinstance(v, str) and v.startswith('='):
                getattr(o.par, k).expr = v[1:]
            else:
                setattr(o.par, k, v)
        nodes.setdefault(sec, []).append(o)
        return o

    def wire(dst, *srcs):
        for i, s in enumerate(srcs):
            dst.inputConnectors[i].connect(s)

    X = {'in': 0, 'in2': 220, 'mask': 560, 'comp': 900, 'post': 1240, 'fx': 1720, 'ui': 2260, 'out': 2600}
    dy = -150

    # ⓪ 大腦 / 狀態 CHOP（放在最下面一排）
    yc = -1350
    st = mk(constantCHOP, 'state', 'ctrl', 0, yc)
    _const(st, ('W', 'H', 'src', 'bgsep', 'sharp', 'masksharp', 'has_text', 'eng_ok'))
    st.par.const0value, st.par.const1value = 687, 1024
    fxc = mk(constantCHOP, 'fx_ctrl', 'ctrl', 220, yc)
    _const(fxc, ('face', 'mouth', 'brow', 'still', 'wake'))
    fxc.par.const3value = 1.0
    lg = mk(textDAT, 'logic', 'ctrl', 440, yc); lg.text = LOGIC
    tk = mk(executeDAT, 'tick', 'ctrl', 660, yc); tk.text = TICK; tk.par.framestart = True
    pc = mk(parameterexecuteDAT, 'par_cb', 'ctrl', 880, yc); pc.text = PARCB
    pc.par.op = c.path; pc.par.pars = 'Reloadprep Prepdir Enginetop'; pc.par.custom = True; pc.par.builtin = False

    # ① 輸入
    y0 = 0
    fb = mk(constantTOP, 'eng_fallback', 'in', X['in'], y0, outputresolution='custom', resolutionw=64, resolutionh=64,
            colorr=0, colorg=0, colorb=0, alpha=1)
    ei = mk(selectTOP, 'eng_in', 'in', X['in'], y0 + dy, top=fb.path)
    ef = mk(flipTOP, 'eng_flip', 'in', X['in'], y0 + 2 * dy, flipy='=parent().par.Flipy'); wire(ef, ei)
    er = mk(reorderTOP, 'eng_rgb', 'in', X['in'], y0 + 3 * dy, outputredchan='red', outputgreenchan='green',
            outputbluechan='blue', outputalphachan='one'); wire(er, ef)
    preps = {}
    for i, f in enumerate(('photo', 'clean_bg', 'zone', 'fill')):
        preps[f] = mk(moviefileinTOP, 'prep_' + f, 'in', X['in2'], y0 + i * dy,
                      file='', loadingerrorimage='zero')   # 檔名由大腦 logic 填

    # ② 遮罩
    ea = mk(monochromeTOP, 'eng_alpha', 'mask', X['mask'], y0, rgb='alpha', alpha='one'); wire(ea, ef)
    fa = mk(levelTOP, 'fill_amt', 'mask', X['mask'], y0 + dy, brightness1='=parent().par.Bgfill'); wire(fa, preps['fill'])
    ms = mk(compositeTOP, 'm_screen', 'mask', X['mask'], y0 + 2 * dy, operand='screen'); wire(ms, ea, fa)
    mz = mk(compositeTOP, 'm_zone', 'mask', X['mask'], y0 + 3 * dy, operand='multiply'); wire(mz, ms, preps['zone'])
    mf = mk(blurTOP, 'm_feather', 'mask', X['mask'], y0 + 4 * dy, type='gaussian', size='=parent().par.Feather',
            extend='hold'); wire(mf, mz)

    # ③ 合成
    mu = mk(switchTOP, 'mask_use', 'mask', X['mask'], y0 + 5 * dy, index="=int(op('state')['masksharp'].eval())")
    wire(mu, fb, mf)   # 沒引擎 / PNG 不齊時不去碰遮罩那串（不會讀不存在的檔）
    cm = mk(matteTOP, 'comp_matte', 'comp', X['comp'], y0, mattechannel='luminance'); wire(cm, er, preps['clean_bg'], mf)
    cs = mk(switchTOP, 'comp_sw', 'comp', X['comp'], y0 + dy, index="=int(op('state')['bgsep'].eval())"); wire(cs, er, cm)
    wb = mk(textTOP, 'wait_bg', 'comp', X['comp'], y0 + 2 * dy, text='AI 肖像準備中…', font=FONT,
            outputresolution='custom', resolutionw='=' + W, resolutionh='=' + H,
            fontsizexunit='fract', fontsizeyunit='fract', fontsizex=0.045, fontsizey=0.045,
            alignx='center', aligny='center', fontcolorr=0.85, fontcolorg=0.78, fontcolorb=0.62,
            bgcolorr=0.06, bgcolorg=0.05, bgcolorb=0.045, bgalpha=1.0)
    ss = mk(switchTOP, 'src_switch', 'comp', X['comp'], y0 + 3 * dy, index="=int(op('state')['src'].eval())")
    wire(ss, wb, preps['photo'], cs)
    rf = mk(fitTOP, 'res_fit', 'comp', X['comp'], y0 + 4 * dy, fit='fitbest', outputresolution='custom',
            resolutionw='=' + W, resolutionh='=' + H); wire(rf, ss)

    # ④ 後製
    pb = mk(blurTOP, 'post_blur', 'post', X['post'], y0, type='box', size=3, extend='hold'); wire(pb, rf)
    ps, _ = _glsl(c, 'post_sharp', GLSL_SHARP, [('uP', ("op('state')['sharp']", "op('state')['masksharp']", '0', '0'))])
    ps.nodeX, ps.nodeY = X['post'], y0 + dy; nodes['post'].append(ps); wire(ps, rf, pb, mu)
    pl = mk(levelTOP, 'post_level', 'post', X['post'], y0 + 2 * dy, brightness1='=parent().par.Brightness',
            contrast='=parent().par.Contrast'); wire(pl, ps)
    ph = mk(hsvadjustTOP, 'post_hsv', 'post', X['post'], y0 + 3 * dy, saturationmult='=parent().par.Saturation')
    wire(ph, pl)

    # ⑤ 特效
    F = "op('fx_ctrl')['%s']"
    amt = 'parent().par.Fxamount'
    fo, _ = _glsl(c, 'fx_oil', GLSL_OIL, [('uP', (amt, F % 'still', 'absTime.seconds', 'parent().par.Fxfaceprotect'))])
    ff, _ = _glsl(c, 'fx_frame', GLSL_FRAME, [('uP', (amt, F % 'face', 'absTime.seconds', '0'))])
    fw, _ = _glsl(c, 'fx_wake', GLSL_WAKE, [('uP', (amt, F % 'wake', 'absTime.seconds', '0')),
                                            ('uC', ('parent().par.Fxcenterx', 'parent().par.Fxcentery', '0', '0'))])
    for i, g in enumerate((fo, ff, fw)):
        g.nodeX, g.nodeY = X['fx'], y0 + i * dy
        nodes.setdefault('fx', []).append(g)
    wire(fo, ph, mu); wire(ff, ph); wire(fw, ph)
    fs = mk(switchTOP, 'fx_switch', 'fx', X['fx'], y0 + 3 * dy, index='=parent().par.Fxmode.menuIndex')
    wire(fs, ph, fo, ff, fw)

    # ⑥ UI
    ut = mk(textTOP, 'ui_text', 'ui', X['ui'], y0, text='', font=FONT, outputresolution='custom',
            resolutionw='=' + W, resolutionh='=max(64, int(%s * 0.12))' % H,
            fontsizexunit='pixels', fontsizeyunit='pixels', fontsizex='=max(14, %s * 0.034)' % H,
            fontsizey='=max(14, %s * 0.034)' % H, alignx='center', aligny='center', linespacing=0.0,
            fontcolorr=1, fontcolorg=1, fontcolorb=1, bgcolorr=0, bgcolorg=0, bgcolorb=0, bgalpha=0.6)
    uo = mk(overTOP, 'ui_over', 'ui', X['ui'], y0 + dy, size='input2', prefit='nativeres', justifyv='bottom',
            justifyh='center'); wire(uo, ut, fs)
    us = mk(switchTOP, 'ui_switch', 'ui', X['ui'], y0 + 2 * dy, index="=int(op('state')['has_text'].eval())")
    wire(us, fs, uo)

    # ⑦ 輸出：out1＝乾淨畫面（投影）；ui_preview＝有狀態字的版本（只給筆電看，主 build 的 OUT_laptop 用）
    o1 = mk(outTOP, 'out1', 'out', X['out'], y0); wire(o1, fs)
    up = mk(nullTOP, 'ui_preview', 'out', X['out'], y0 + dy); wire(up, us)
    c.par.opviewer = './out1'

    # docked GLSL DAT 跟著自己的 glsl 放
    for g in (ps, fo, ff, fw):
        d = g.par.pixeldat.eval()
        if d is not None:
            d.nodeX, d.nodeY = g.nodeX + 150, g.nodeY
        for dk in list(g.docked):
            if dk is d:
                continue
            if dk.name.endswith('_compute'):     # 像素模式用不到 compute shader，刪掉讓畫面乾淨
                g.par.computedat = ''
                dk.destroy()
            else:                                # _info：編譯錯誤會顯示在這裡
                dk.nodeX, dk.nodeY = g.nodeX + 290, g.nodeY

    # 便利貼：每區一個 annotate，框住該區節點
    for sec, ops in nodes.items():
        title, body = NOTES[sec]
        allops = list(ops)
        for o in ops:
            if o.isTOP and o.OPType == 'glslTOP':
                allops += list(o.docked)
        x0 = min(o.nodeX for o in allops) - 30
        x1 = max(o.nodeX + o.nodeWidth for o in allops) + 30
        y_lo = min(o.nodeY for o in allops) - 30
        y_hi = max(o.nodeY + o.nodeHeight for o in allops) + 30
        wbox = max(x1 - x0, 300 if sec not in ('out',) else 200)
        if sec in ('in', 'ctrl'):
            wbox = max(wbox, 420)
        per_line = max(8, int((wbox - 20) / 13))           # 一行大約放幾個字（12pt 中文）
        nlines = sum(1 + len(ln) // per_line for ln in body.split('\n'))
        text_h = 46 + nlines * 20
        a = c.create(annotateCOMP, 'note_' + sec)
        a.par.Titletext = title
        a.par.Bodytext = body
        a.par.Bodyfontsize = 12
        a.par.Titleheight = 26
        a.par.Bodywordwrap = True
        a.par.Backcolorr, a.par.Backcolorg, a.par.Backcolorb = COLORS[sec]
        a.par.Backcoloralpha = 0.85
        a.nodeX, a.nodeY = x0, y_lo
        a.nodeWidth, a.nodeHeight = wbox, (y_hi - y_lo) + text_h
    return c
