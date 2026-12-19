# =====================================================================
#  階段 1｜照片跟著我的臉動  build/stage1_face.py
# ---------------------------------------------------------------------
#  用法：
#   1. 在 /project1 裡新增一個 Text DAT（例如 build_stage1）
#   2. 把這整個檔案的內容貼進去
#   3. 在 Text DAT 上按右鍵 → Run Script
#   4. 會蓋出 /project1/stage1_face，打開裡面的 portrait_out 看人像
#   5. 看 build_log，[TODO] 都處理完之後按 Ctrl+S 存檔
#
#  重複執行是安全的：會先刪掉舊的 stage1_face 再重蓋。
#  這個階段「不用」網路、「不用」Gemini 額度。
#
#  參數名稱來源：在 TD 2025.33230 裡實際建立節點、列出 n.pars() 查證
#  （和 docs.derivative.ca 相同）。MediaPipe 的參數是插件的自訂參數，
#  一樣在 TD 裡列出 customPars 查證。
# =====================================================================
import os
import sys
import importlib

# ---------- 你可能需要改的設定 ----------
REPO_DIR_FALLBACK = r'C:\Users\21123\OneDrive\Desktop\Antigravity\td_digital_human'
STAGE_NAME = 'stage1_face'
STAGE_INDEX = 1
PORTRAIT_REL = 'assets/portrait.jpg'      # 人像照片（相對於專案資料夾）
OUT_W, OUT_H = 640, 954                   # 人像輸出解析度（蒙娜麗莎的比例 960x1431）
CAM_W, CAM_H = 640, 480                   # MediaPipe 用的攝影機解析度（小一點比較順）
# MediaPipe 插件（免費、MIT 授權）放在哪裡：會依序找下面這些資料夾
MEDIAPIPE_DIRS = [
    r'C:/Users/21123/OneDrive/Documents/Derivative/Palette/MediaPipe',
    r'C:/Users/21123/Documents/TD_tools/mediapipe-touchdesigner/release/toxes',
]
# 蒙娜麗莎的五官位置（0~1；左下角是 0,0）。換照片時改 stage1_face 的 Portrait 參數頁就好。
DEFAULT_FEATURES = dict(
    Facecenter=(0.450, 0.735), Facesize=(0.150, 0.110),
    Lefteye=(0.394, 0.771), Righteye=(0.508, 0.769), Eyesize=(0.034, 0.013),
    Mouth=(0.450, 0.684), Mouthsize=(0.055, 0.022),
    Neck=(0.450, 0.630),
)
# ---------------------------------------

ROOT = me.parent()
TAG = '[stage1]'
_log_lines = []
_log_dat = None


# ---------- 小工具：紀錄 ----------
def log(level, msg):
    """level: OK / INFO / WARN / TODO（要你手動確認）/ FAIL"""
    line = '[%s] %s' % (level, msg)
    print(TAG, line)
    _log_lines.append(line)
    if _log_dat is not None:
        try:
            _log_dat.text = '\n'.join(_log_lines)
        except Exception:
            pass


# ---------- 小工具：建立節點、設定參數、接線（失敗不中斷）----------
def make(parent, op_type, name, x, y, comment=''):
    try:
        o = parent.create(op_type, name)
        o.nodeX = x
        o.nodeY = y
        if comment:
            o.comment = comment
        return o
    except Exception as e:
        log('FAIL', '建立節點 %s 失敗：%s' % (name, e))
        return None


def setp(o, name, value):
    if o is None:
        return False
    p = getattr(o.par, name, None)
    if p is None:
        log('TODO', '%s 找不到參數 "%s"，請手動確認（想設成 %r）' % (o.path, name, value))
        return False
    try:
        p.val = value
        return True
    except Exception as e:
        log('TODO', '%s.par.%s 設成 %r 失敗：%s，請手動設定' % (o.path, name, value, e))
        return False


def setx(o, name, expr):
    """把參數設成「運算式」（就是你學過的 CHOP Reference：用數字控制參數）。"""
    if o is None:
        return False
    p = getattr(o.par, name, None)
    if p is None:
        log('TODO', '%s 找不到參數 "%s"，請手動確認（想設成運算式 %s）' % (o.path, name, expr))
        return False
    try:
        p.expr = expr
        p.mode = ParMode.EXPRESSION
        return True
    except Exception as e:
        log('TODO', '%s.par.%s 設運算式失敗：%s' % (o.path, name, e))
        return False


def wire(a, b, out_i=0, in_i=0):
    if a is None or b is None:
        return
    try:
        a.outputConnectors[out_i].connect(b.inputConnectors[in_i])
    except Exception as e:
        log('TODO', '接線 %s → %s 失敗：%s，請手動接' % (a.name, b.name, e))


def find_repo_dir():
    here = project.folder
    candidates = [here, os.path.dirname(here), REPO_DIR_FALLBACK]
    for c in candidates:
        if c and os.path.isfile(os.path.join(c, 'python', 'dh_env.py')):
            return os.path.normpath(c)
    return None


def find_tox(name):
    for d in MEDIAPIPE_DIRS:
        p = os.path.join(d, name + '.tox')
        if os.path.isfile(p):
            return p.replace('\\', '/')
    return None


README_TEXT = """階段 1｜照片跟著我的臉動 — README
=====================================
這個 COMP 在做什麼：
  攝影機 → MediaPipe 抓你的臉 → 算出幾個數字（頭的位置、歪頭、眨眼、張嘴）
  → 這些數字去「控制」人像照片上幾個 Transform / Circle 的參數 → 人像跟著你動。

三條路（從上到下）：
  第 1 排 臉部偵測：MediaPipe → face_tracking → face_features → face_src
  第 2 排 數字整理：face_src / test_ctrl → src_switch → ctrl_raw（算公式）→ ctrl_lag（平滑）→ face_ctrl
  第 3 排 人像變形：portrait_src → 張嘴 → 眨眼 → 頭部移動 → portrait_out

最重要的兩個節點：
  face_ctrl    所有控制數字（head_x head_y head_rot head_scale blink_l blink_r blink mouth smile face_found）
  portrait_out 最後的人像畫面

沒有人在鏡頭前也能測：點 stage1_face → 參數面板 → Control 頁 → Source 改成 Test，
再去改 test_ctrl 裡的數字（例如 mouth_open 改 1，嘴巴就張開）。

換照片：Portrait 頁的 Portrait File 選新照片，再把五官位置（Left Eye、Mouth…）改成新照片的位置。
講義：docs/stage1.md
"""

API_TEXT = """# api — 給其他階段呼叫的函式（階段 4、5 會用）
# 用法：op('/project1/stage1_face/api').module.set_external(mouth=0.5)

def set_external(mouth=None, expression=None, tilt=None, nod=None, smile=None):
\t\"\"\"從外面控制人像。
\tmouth      0~1：外部嘴巴（例如 AI 說話的音量）
\texpression 'neutral' / 'smile'：表情（等於 smile=0 或 smile=1）
\tsmile      0~1：微笑程度（階段 5 的狀態機用）
\ttilt       歪頭（度數，正數往左歪）
\tnod        點頭（上下位移，大約 -0.02~0.02）\"\"\"
\text = op('ext_ctrl')
\tif mouth is not None:
\t\text.par.const0value = max(0.0, min(1.0, float(mouth)))
\tif expression is not None:
\t\text.par.const1value = 1.0 if expression == 'smile' else 0.0
\tif smile is not None:
\t\text.par.const1value = max(0.0, min(1.0, float(smile)))
\tif tilt is not None:
\t\text.par.const2value = float(tilt)
\tif nod is not None:
\t\text.par.const3value = float(nod)
\treturn True
"""

# ctrl_raw 的每一個通道：(名字, 公式)。公式就是「CHOP Reference」，每一格都會重新算。
# s = 來源（真的臉或測試數字），P = 這個階段 COMP 的自訂參數
S = "op('src_switch')"
E = "op('ext_ctrl')"
P = "parent().par"
STAGE4_MOUTH = ("(op('/project1/stage4_tts/mouth')['mouth_open'].eval() "
                "if parent().par.Followprev and op('/project1/stage4_tts/mouth') is not None "
                "and op('/project1/stage4_tts/mouth')['mouth_open'] is not None else 0)")
CTRL_FORMULAS = [
    ('head_x',     "%s['face_tx'] * %s.Movegain" % (S, P)),
    ('head_y',     "-%s['face_ty'] * %s.Movegain + %s['nod']" % (S, P, E)),
    ('head_rot',   "(%s['head_roll'] - 0.5) * %s.Rotgain + %s['tilt']" % (S, P, E)),
    ('head_scale', "1 + (%s['face_size'] - %s.Neutralsize) * %s.Scalegain" % (S, P, P)),
    ('blink_l',    "%s['blink_l']" % S),
    ('blink_r',    "%s['blink_r']" % S),
    ('blink',      "max(%s['blink_l'], %s['blink_r'])" % (S, S)),
    ('mouth',      "max(%s['mouth_open'], %s['mouth'], %s)" % (S, E, STAGE4_MOUTH)),
    ('smile',      "max(%s['smile'], %s['smile'])" % (S, E)),
    ('face_found', "%s['face_active']" % S),
]
# 測試數字（沒有臉的時候用）：名字要和 face_features 輸出的一樣
TEST_VALUES = [
    ('face_tx', 0.0), ('face_ty', 0.0), ('face_size', 0.2), ('head_roll', 0.5),
    ('blink_l', 0.0), ('blink_r', 0.0), ('mouth_open', 0.0), ('smile', 0.0), ('face_active', 0.0),
]
FACE_CHANNELS = ' '.join(n for n, _ in TEST_VALUES)


def add_custom_pars(stage):
    """在 stage1_face 上做出好調的參數面板（數字控制參數）。"""
    try:
        pg = stage.appendCustomPage('Control')
        p = pg.appendMenu('Source', label='Source')[0]
        p.menuNames = ['live', 'test']
        p.menuLabels = ['Live（攝影機）', 'Test（用 test_ctrl 的數字）']
        p.default = 'live'
        p.val = 'live'
        p = pg.appendToggle('Followprev', label='Follow Stage 4 Mouth')[0]
        p.default = True
        p.val = True
        for name, label, val, lo, hi in (
                ('Movegain', 'Move Gain', 0.25, 0, 1),
                ('Rotgain', 'Rotate Gain (deg)', 40, 0, 90),
                ('Scalegain', 'Scale Gain', 0.6, 0, 2),
                ('Neutralsize', 'Neutral Face Size', 0.2, 0.05, 0.5),
                ('Smooth', 'Smooth (sec)', 0.08, 0, 0.5),
                ('Blinkstrength', 'Blink Strength', 1.0, 0, 1.5),
                ('Mouthstrength', 'Mouth Strength', 1.0, 0, 2)):
            p = pg.appendFloat(name, label=label)[0]
            p.default = val
            p.val = val
            p.normMin, p.normMax = lo, hi
        pg2 = stage.appendCustomPage('Portrait')
        p = pg2.appendFile('Portraitfile', label='Portrait File')[0]
        repo = find_repo_dir() or REPO_DIR_FALLBACK
        p.val = os.path.join(repo, PORTRAIT_REL).replace('\\', '/')
        for name, (x, y) in DEFAULT_FEATURES.items():
            pp = pg2.appendXY(name, label=name)
            pp[0].default, pp[1].default = x, y
            pp[0].val, pp[1].val = x, y
        log('OK', '自訂參數做好了：Control 頁（來源、增益）、Portrait 頁（照片和五官位置）')
    except Exception as e:
        log('FAIL', '自訂參數建立失敗：%s' % e)


def circle(stage, name, x, y, cx_expr, cy_expr, rx_expr, ry_expr, soft, fill=None, comment=''):
    """畫一個橢圓遮罩。中心 = 五官位置（0~1）減 0.5，因為 Circle TOP 的中心 0 是畫面正中間。"""
    c = make(stage, circleTOP, name, x, y, comment)
    setp(c, 'outputresolution', 'custom')
    setp(c, 'resolutionw', OUT_W)
    setp(c, 'resolutionh', OUT_H)
    setp(c, 'centerunit', 'fraction')
    setp(c, 'radiusunit', 'fraction')
    setp(c, 'softnessunit', 'fraction')
    setx(c, 'centerx', cx_expr + ' - 0.5')
    setx(c, 'centery', cy_expr + ' - 0.5')
    setx(c, 'radiusx', rx_expr)
    setx(c, 'radiusy', ry_expr)
    setp(c, 'softness', soft)
    setp(c, 'bgalpha', 1)          # 黑底不透明 → 當遮罩用
    if fill is not None:           # fill = (r,g,b) 的運算式或數字
        for ch, v in zip(('fillcolorr', 'fillcolorg', 'fillcolorb'), fill):
            if isinstance(v, str):
                setx(c, ch, v)
            else:
                setp(c, ch, v)
    return c


def build():
    global _log_dat

    # ---- 0. 安全檢查：不要把自己刪掉 ----
    if me.path.startswith(ROOT.path.rstrip('/') + '/' + STAGE_NAME + '/'):
        print(TAG, '[FAIL] 請把這個腳本放在 %s 外面再執行' % STAGE_NAME)
        return
    old = ROOT.op(STAGE_NAME)
    if old is not None:
        old.destroy()

    stage = make(ROOT, baseCOMP, STAGE_NAME, 0, -STAGE_INDEX * 150, '階段 1：照片跟著我的臉動')
    if stage is None:
        return
    stage.color = (0.35, 0.55, 0.35)

    # ---- 1. 說明、紀錄、api ----
    readme = make(stage, textDAT, 'README', -400, 200)
    if readme is not None:
        readme.text = README_TEXT
    _log_dat = make(stage, textDAT, 'build_log', -400, 0, '檢查結果在這裡')
    log('INFO', '開始建置 %s' % stage.path)
    api = make(stage, textDAT, 'api', -400, -200, '給其他階段呼叫：set_external(mouth=...)')
    if api is not None:
        setp(api, 'language', 'python')
        api.text = API_TEXT

    repo = find_repo_dir()
    if repo is None:
        log('TODO', '找不到專案資料夾，請改腳本最上面的 REPO_DIR_FALLBACK')
    add_custom_pars(stage)

    # ---- 2. 第 1 排：臉部偵測（MediaPipe 插件）----
    mp_tox = find_tox('MediaPipe')
    ft_tox = find_tox('face_tracking')
    ff_tox = find_tox('face_features')
    mp = ft = ff = None
    if mp_tox and ft_tox and ff_tox:
        try:
            mp = stage.loadTox(mp_tox)
            mp.name = 'MediaPipe'
            mp.nodeX, mp.nodeY = 0, 400
            # 187MB 的插件用「連結」的方式，不存進 .toe（存檔才不會變超大）
            setp(mp, 'externaltox', mp_tox)
            setp(mp, 'enableexternaltox', True)
            # 只開「臉部特徵點」，其他偵測全部關掉 → 筆電比較順
            for n in ('Detectgestures', 'Detectposes', 'Detectobjects', 'Detectfaces',
                      'Detectimages', 'Detectimageembeddings', 'Detectsegments'):
                setp(mp, n, False)
            setp(mp, 'Detectfacelandmarks', True)
            # 攝影機共用：有 OBS 虛擬攝影機就優先用它（不會跟其他 TD 專案搶攝影機）
            try:
                if 'OBS Virtual Camera' in list(mp.par.Webcam.menuLabels):
                    mp.par.Webcam = 'OBS Virtual Camera'
            except Exception:
                pass
            setp(mp, 'Fnumfaces', 1)
            setp(mp, 'Fblendshapes', True)       # 表情係數（眨眼、張嘴…）
            setp(mp, 'Ftransmtrx', True)         # 頭部轉動矩陣
            setp(mp, 'Resolutionw', CAM_W)
            setp(mp, 'Resolutionh', CAM_H)
            log('OK', '已載入 MediaPipe：%s（只開臉部特徵點）' % mp_tox)
            # face_tracking 是 Container COMP，寬高預設去讀「外層」的寬高；
            # 我們的外層是 Base COMP（沒有寬高）→ 一載入就會紅字。
            # 所以先載入到一個暫時的 Container COMP 裡，把寬高改成數字，再複製過來。
            tmp = stage.create(containerCOMP, '_tmp_load')
            ft_tmp = tmp.loadTox(ft_tox)
            for n, v in (('w', CAM_W), ('h', CAM_H)):
                p = getattr(ft_tmp.par, n, None)
                if p is not None:
                    p.mode = ParMode.CONSTANT
                    p.val = v
            ft = stage.copy(ft_tmp, name='face_tracking')
            tmp.destroy()
            ft.nodeX, ft.nodeY = 250, 400
            ff = stage.loadTox(ff_tox)
            ff.name = 'face_features'
            ff.nodeX, ff.nodeY = 500, 400
            setp(ff, 'Aspect', CAM_W / CAM_H)     # 攝影機是 4:3，不是預設的 16:9
            # MediaPipe 的輸出順序（TD 裡查過）：1 = face_landmarks、8 = video
            # face_tracking 的輸出：1 = transformation_matricies、2 = blend_shapes、3 = facePoints
            # face_features 的輸入：0 = video、1 = points、2 = blend、3 = matrix
            wire(mp, ft, 1, 0)
            wire(mp, ff, 8, 0)
            wire(ft, ff, 3, 1)
            wire(ft, ff, 2, 2)
            wire(ft, ff, 1, 3)
            log('OK', '已接好 MediaPipe → face_tracking → face_features')
        except Exception as e:
            log('FAIL', '載入 MediaPipe 插件失敗：%s（還是可以用 Test 模式）' % e)
    else:
        log('TODO', '找不到 MediaPipe 插件（MediaPipe / face_tracking / face_features .tox）。'
                    '請改腳本最上面的 MEDIAPIPE_DIRS。沒有插件也可以先用 Test 模式。')

    face_src = make(stage, selectCHOP, 'face_src', 750, 400, '從 face_features 拿出要用的數字')
    if ff is not None:
        setp(face_src, 'chops', ff.path + '/features_out')
    setp(face_src, 'channames', FACE_CHANNELS)

    # 攝影機 + 臉部點點的畫面（除錯用）
    face_view = make(stage, selectTOP, 'face_view', 750, 600, '攝影機看到的你（有臉部特徵點）')
    if ff is not None:
        setp(face_view, 'top', ff.path + '/viz_out')

    # ---- 3. 第 2 排：數字整理 ----
    test_ctrl = make(stage, constantCHOP, 'test_ctrl', 750, 150, 'Test 模式用的假數字：改這裡就能測')
    for i, (n, v) in enumerate(TEST_VALUES):
        setp(test_ctrl, 'const%dname' % i, n)
        setp(test_ctrl, 'const%dvalue' % i, v)

    src_switch = make(stage, switchCHOP, 'src_switch', 1000, 300, '0 = 攝影機、1 = 測試數字')
    wire(face_src, src_switch, 0, 0)
    wire(test_ctrl, src_switch, 0, 1)
    # 選 Test，或是攝影機沒抓到臉的時候，都用測試數字（人像會回到正面不動）
    setx(src_switch, 'index',
         "1 if parent().par.Source == 'test' or op('face_src').numChans == 0 "
         "or op('face_src')['face_active'] is None or op('face_src')['face_active'] < 0.5 else 0")

    ext_ctrl = make(stage, constantCHOP, 'ext_ctrl', 1000, 100, '外部控制：階段 4、5 用 api 改這裡')
    for i, (n, v) in enumerate((('mouth', 0.0), ('smile', 0.0), ('tilt', 0.0), ('nod', 0.0))):
        setp(ext_ctrl, 'const%dname' % i, n)
        setp(ext_ctrl, 'const%dvalue' % i, v)

    ctrl_raw = make(stage, constantCHOP, 'ctrl_raw', 1250, 300, '每個通道都是一條公式（點開看 value 欄位）')
    for i, (n, f) in enumerate(CTRL_FORMULAS):
        setp(ctrl_raw, 'const%dname' % i, n)
        setx(ctrl_raw, 'const%dvalue' % i, f)

    ctrl_lag = make(stage, lagCHOP, 'ctrl_lag', 1450, 300, '平滑：讓動作不要抖')
    wire(ctrl_raw, ctrl_lag)
    setp(ctrl_lag, 'lagunit', 'seconds')
    setx(ctrl_lag, 'lag1', 'parent().par.Smooth')
    setx(ctrl_lag, 'lag2', 'parent().par.Smooth')

    face_ctrl = make(stage, nullCHOP, 'face_ctrl', 1650, 300, '★ 所有控制數字都從這裡拿')
    wire(ctrl_lag, face_ctrl)

    status_src = make(stage, constantCHOP, 'status_src', 1650, 100)
    for i, (n, f) in enumerate((('busy', '0'), ('seq', '0'), ('face_found', "op('face_ctrl')['face_found']"))):
        setp(status_src, 'const%dname' % i, n)
        setx(status_src, 'const%dvalue' % i, f)
    status = make(stage, nullCHOP, 'status', 1850, 100, '給其他階段看的狀態')
    wire(status_src, status)

    F = "op('face_ctrl')"
    PP = 'parent().par.'

    # ---- 4. 第 3 排：人像變形（全部是 TOP，很輕）----
    y = -300
    src = make(stage, moviefileinTOP, 'portrait_src', 0, y, '人像照片')
    setx(src, 'file', PP + 'Portraitfile')
    setp(src, 'outputresolution', 'custom')
    setp(src, 'resolutionw', OUT_W)
    setp(src, 'resolutionh', OUT_H)
    setp(src, 'fillmode', 'fill')

    # 4-1 張嘴：嘴巴以下往下拉長，中間疊一個暗色橢圓（嘴巴裡面）
    mouth_stretch = make(stage, transformTOP, 'mouth_stretch', 200, y, '嘴巴往下拉開')
    wire(src, mouth_stretch)
    setp(mouth_stretch, 'punit', 'fraction')
    setx(mouth_stretch, 'px', PP + 'Mouthx')
    setx(mouth_stretch, 'py', PP + 'Mouthy + ' + PP + 'Mouthsizey * 0.3')   # 支點在上嘴唇
    setx(mouth_stretch, 'sy', '1 + %s["mouth"] * 0.6 * %sMouthstrength' % (F, PP))
    setx(mouth_stretch, 'sx', '1 + %s["smile"] * 0.08' % F)
    setp(mouth_stretch, 'extend', 'hold')

    mouth_dark = circle(stage, 'mouth_dark', 200, y - 150,
                        PP + 'Mouthx', PP + 'Mouthy - %s["mouth"] * %sMouthsizey * 0.35' % (F, PP),
                        PP + 'Mouthsizex * 0.8', PP + 'Mouthsizey * %s["mouth"] * 0.75 * %sMouthstrength' % (F, PP),
                        0.008, fill=(0.18, 0.06, 0.05), comment='嘴巴裡面（暗紅色），張越大越高')
    setp(mouth_dark, 'bgalpha', 0)       # 這個不是遮罩，背景要透明
    setp(mouth_dark, 'fillalpha', 0.95)  # 不要全黑，看起來比較像嘴巴裡的陰影
    mouth_open = make(stage, compositeTOP, 'mouth_open_img', 400, y, '暗色橢圓疊在拉開的嘴上')
    wire(mouth_dark, mouth_open, 0, 0)
    wire(mouth_stretch, mouth_open, 0, 1)
    setp(mouth_open, 'operand', 'over')

    mouth_mask = circle(stage, 'mouth_mask', 400, y - 150, PP + 'Mouthx', PP + 'Mouthy - ' + PP + 'Mouthsizey',
                        PP + 'Mouthsizex * 1.7', PP + 'Mouthsizey * 3.2', 0.03, comment='只改嘴巴附近（白色 = 會變的地方）')
    mouth_done = make(stage, matteTOP, 'mouth_done', 600, y, '只在嘴巴遮罩裡換成張嘴的圖')
    wire(mouth_open, mouth_done, 0, 0)
    setp(mouth_done, 'mattechannel', 'luminance')   # 預設是 alpha！我們的遮罩用「亮度」：白＝換、黑＝不換
    wire(src, mouth_done, 0, 1)
    wire(mouth_mask, mouth_done, 0, 2)

    # 4-2 眨眼：把眼睛上方的皮膚往下移，蓋住眼睛；眨眼越多，蓋得越多
    lid = make(stage, transformTOP, 'eyelid', 800, y, '整張圖往下移一點 = 眼皮')
    wire(mouth_done, lid)
    setp(lid, 'tunit', 'fraction')
    setx(lid, 'ty', '-' + PP + 'Eyesizey * 1.6')
    setp(lid, 'extend', 'hold')
    eye_l = circle(stage, 'eye_mask_l', 800, y - 150, PP + 'Lefteyex', PP + 'Lefteyey',
                   PP + 'Eyesizex', PP + 'Eyesizey * 1.4', 0.008,
                   fill=tuple('min(1, %s["blink_l"] * %sBlinkstrength)' % (F, PP) for _ in range(3)),
                   comment='左眼遮罩：亮度 = 眨眼程度')
    eye_r = circle(stage, 'eye_mask_r', 800, y - 300, PP + 'Righteyex', PP + 'Righteyey',
                   PP + 'Eyesizex', PP + 'Eyesizey * 1.4', 0.008,
                   fill=tuple('min(1, %s["blink_r"] * %sBlinkstrength)' % (F, PP) for _ in range(3)),
                   comment='右眼遮罩：亮度 = 眨眼程度')
    eye_mask = make(stage, compositeTOP, 'eye_mask', 1000, y - 150, '兩眼遮罩加在一起')
    wire(eye_l, eye_mask, 0, 0)
    wire(eye_r, eye_mask, 0, 1)
    setp(eye_mask, 'operand', 'add')
    blink_done = make(stage, matteTOP, 'blink_done', 1000, y, '眼睛的地方換成眼皮')
    wire(lid, blink_done, 0, 0)
    setp(blink_done, 'mattechannel', 'luminance')   # 預設是 alpha！我們的遮罩用「亮度」：白＝換、黑＝不換
    wire(mouth_done, blink_done, 0, 1)
    wire(eye_mask, blink_done, 0, 2)

    # 4-3 頭部：整顆頭（用柔邊橢圓切出來）跟著你移動、歪頭、縮放
    head = make(stage, transformTOP, 'head_move', 1200, y, '頭：位移、旋轉、縮放')
    wire(blink_done, head)
    setp(head, 'tunit', 'fraction')
    setp(head, 'punit', 'fraction')
    setx(head, 'px', PP + 'Neckx')
    setx(head, 'py', PP + 'Necky')
    setx(head, 'tx', F + '["head_x"]')
    setx(head, 'ty', F + '["head_y"]')
    setx(head, 'rotate', F + '["head_rot"]')
    setx(head, 'sx', F + '["head_scale"]')
    setx(head, 'sy', F + '["head_scale"]')
    setp(head, 'extend', 'hold')
    head_mask = circle(stage, 'head_mask', 1200, y - 150, PP + 'Facecenterx', PP + 'Facecentery',
                       PP + 'Facesizex', PP + 'Facesizey * 1.6', 0.05, comment='頭的範圍（柔邊）')
    head_mask_move = make(stage, transformTOP, 'head_mask_move', 1400, y - 150, '遮罩也跟著頭一起動')
    wire(head_mask, head_mask_move)
    for n in ('tunit', 'punit'):
        setp(head_mask_move, n, 'fraction')
    for n in ('px', 'py', 'tx', 'ty', 'rotate', 'sx', 'sy'):
        setx(head_mask_move, n, "op('head_move').par.%s" % n)
    head_done = make(stage, matteTOP, 'head_done', 1400, y, '動過的頭疊回原本的身體')
    wire(head, head_done, 0, 0)
    setp(head_done, 'mattechannel', 'luminance')   # 預設是 alpha！我們的遮罩用「亮度」：白＝換、黑＝不換
    wire(src, head_done, 0, 1)
    wire(head_mask_move, head_done, 0, 2)

    out = make(stage, nullTOP, 'portrait_out', 1600, y, '★ 最後的人像')
    wire(head_done, out)
    try:
        out.viewer = True
        stage.par.opviewer = out.path   # 從外面看 stage1_face 就看得到人像
    except Exception:
        pass

    # ---- 5. 檢查 ----
    if repo is not None and not os.path.isfile(os.path.join(repo, PORTRAIT_REL)):
        log('TODO', '找不到人像照片 %s：放一張照片進去，或在 Portrait 頁選別的檔案' % PORTRAIT_REL)
    log('INFO', '約 5 秒後會檢查攝影機和臉部偵測……')
    run("args[0](args[1], args[2])", delayed_check, stage.path, 0, delayFrames=300)


def delayed_check(stage_path, tries):
    stage = op(stage_path)
    if stage is None:
        return
    errs = []
    for o in stage.findChildren(depth=1):
        try:
            e = o.errors(recurse=False)
            if e:
                # 重蓋時，舊的 MediaPipe 被刪掉那一瞬間會留下「殘影」錯誤 → 重新 cook 一次再看
                o.cook(force=True)
                e = o.errors(recurse=False)
        except Exception:
            e = ''
        if e:
            errs.append('%s：%s' % (o.name, e))
    out = stage.op('portrait_out')
    if out is not None:
        out.cook(force=True)
        log('OK' if out.width == OUT_W else 'TODO', 'portrait_out 解析度 %d x %d' % (out.width, out.height))
    mp = stage.op('MediaPipe')
    if mp is not None:
        try:
            log('INFO', 'MediaPipe 用的攝影機：%s（可選：%s）' % (mp.par.Webcam.eval(), ' | '.join(mp.par.Webcam.menuLabels)))
        except Exception:
            pass
        v = mp.op('video')
        if v is not None:
            log('OK' if v.width > 128 else 'TODO', 'MediaPipe 攝影機畫面 %d x %d%s' % (
                v.width, v.height, '' if v.width > 128 else '（還沒有畫面：先確認 OBS 有按「啟動虛擬攝影機」，再到 MediaPipe 按 Reset；沒開 OBS 就在 Webcam 選單選 USB 攝影機）'))
    fc = stage.op('face_ctrl')
    if fc is not None:
        found = fc['face_found']
        log('INFO', '現在有沒有抓到臉：%s（沒有就坐到鏡頭正前方；或把 Source 改 Test 測試）'
            % ('有' if found is not None and found.eval() > 0.5 else '沒有'))
    for e in errs:
        log('TODO', '節點有錯誤：' + e)
    if not errs:
        log('OK', '沒有任何節點錯誤')
    log('INFO', '檢查完成。把 portrait_out 打開來看，對著鏡頭眨眼、張嘴、歪頭試試看。')



try:
    build()
except Exception:
    import traceback as _tb
    log('FAIL', '建置途中出錯（請把下面這段貼給家教）：\n' + _tb.format_exc()[-1200:])
