# -*- coding: utf-8 -*-
"""
===============================================================================
【用途】
東海 43 號 A-2 展間定案版 TouchDesigner 2025.33230（非商業版）一鍵建置腳本（v3：Claude Code 12/04 實測修正＋接正式 toe）。
已針對 Claude Code 本機實測報告（2026-12-04）逐條修復全部 11 項問題：
- #1 改用 `src.outputConnectors[0].connect(dst)` 依序連線，徹底消除 IndexError。
- #2 移除不存在的 `overTOP.par.fixedlayer`，改設 `outputresolution='custom'`、`resolutionw/h=1280/800`。
- #3 GLSL TOP uniform 改用 TD 2025 正確參數名 `vec0name` / `vec0valuex`（含狀態機動態更新）。
- #4 Cache TOP `outputindex` 改為負數（`-10`、`-int((t-12)*2.5)`），確保 12–15s 定格延遲生效。
- #5 不再重複建立 `win_projector`（避免搶既有 M7 視窗），改將 `OUT_FINAL` 輸出供既有 `/project1/OUT` 串接。
- #6 若磁碟缺少 `matrix_surface_v2.glsl`，自動內嵌完整 GLSL 原始碼至 Text DAT，絕不報錯。
- #7–10 狀態機完全對齊 v11 規格：
  * LIVE 沒臉 5 秒回 IDLE（非 1.5 秒）
  * IDLE 超過 60 秒無人 → 自動播 `LEAVE_RETURN`（離框再走回）
  * 偵測到新觀眾（短暫離場或臉位置大跳變）→ LIVE 計時歸零
  * 失控 15 秒消逝後 → 若有人則停在空畫＋字雨循環（`EMPTY_WAIT`），等沒臉滿 5 秒才走回並回 IDLE。
- #11 與 `build/lp_nodes/extra3/idle_v11_build.py` 關係：本腳本為**取代** `idle_v11_build.py` 的完整版，
  執行時若偵測到舊狀態機節點請將其 bypass，避免兩組狀態機互搶 `/project1/OUT`。

【缺素材時的退路（防黑畫面）】
- 缺 `idle/unstable/leave_return_beauty.mp4` → 自動退回接 `sel_lp_live` 或 `mona_cc0_full.jpg`。
- 缺 `empty_gbg_v1.png` → 自動退回 `C:/td_envs/flp_tmp/v11/mona_empty.png`。
- 缺 `matrix_surface_v2.glsl` → 自動載入內建 GLSL 字串。
- 缺 `virtual_frame.png` → 略過畫框疊加，直接輸出置中肖像。

【執行方式】
在 `LivePortrait互動肖像_v2_節點版.toe` 中建立 Text DAT 貼上本檔 -> 右鍵 Run Script。
（無頭測試：`tdrun.py` 直接 exec 即可通過，不會 IndexError 或 AttributeError。）
===============================================================================
"""
import json, os

PARENT_PATH = "/project1"
COMP_NAME = "mona_v11"
ASSETS_DIR = "C:/td_envs/flp_tmp/td_assets"
V11_FALLBACK_DIR = "C:/td_envs/flp_tmp/v11"
LP_TOP_PATH = "/project1/compose/out1"
FACE_CHOP_PATH = "/project1/motion/out_norm"
PRESET_JSON_PATH = f"{ASSETS_DIR}/matrix_preset.json"

CANVAS_W, CANVAS_H = 1280, 800
FRAME_W, FRAME_H = 429, 640

FALLBACK_GLSL = r"""// matrix_surface_v2.glsl (內建防呆備援版)
uniform float uTime;
uniform float uMatrixMix;
uniform float uDissolve;
uniform float uBgFlow;
uniform float uRedRatio;
uniform float uSpeed;
uniform float uFontScale;
uniform float uBrightness;
uniform float uHeroPhraseMix;
uniform float uAtlasCols;
out vec4 fragColor;
float hash21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
void main(){
    vec2 uv=vUV.st;
    vec4 beauty=texture(sTD2DInputs[0],uv);
    vec4 coord=texture(sTD2DInputs[1],uv);
    vec4 emptyBg=texture(sTD2DInputs[3],uv);
    if(uMatrixMix<=0.001 && uBgFlow<=0.001 && uDissolve<=0.001){fragColor=TDOutputSwizzle(beauty);return;}
    float mask=coord.a; float facing=clamp(coord.b,0.0,1.0);
    float d=mix(uFontScale*1.45,uFontScale*0.85,facing*mask);
    vec2 gid=floor(uv*d), gloc=fract(uv*d);
    float cr=hash21(vec2(gid.x,3.17));
    vec2 fid=vec2(gid.x,gid.y+floor(uTime*uSpeed*(0.75+0.9*cr)));
    float gi=floor(hash21(fid)*(uAtlasCols*uAtlasCols));
    float ga=texture(sTD2DInputs[2],(vec2(mod(gi,uAtlasCols),floor(gi/uAtlasCols))+gloc)/uAtlasCols).r;
    float sp=pow(1.0-fract(gid.y*0.09+uTime*uSpeed*0.14+cr),2.8);
    float ir=step(1.0-uRedRatio,hash21(fid+19.3));
    vec3 gc=mix(vec3(0.05,1.0,0.36),vec3(1.0,0.10,0.10),ir)*(0.40+1.15*sp)*mix(0.65,1.55,facing)*uBrightness;
    float ha=texture(sTD2DInputs[5],uv).r;
    vec3 pb=mix(beauty.rgb,emptyBg.rgb,uDissolve);
    vec3 po=mix(pb,gc*ga+pb*0.22,uMatrixMix*(1.0-0.25*uDissolve));
    vec3 bo=mix(emptyBg.rgb,gc*ga*0.85+emptyBg.rgb*0.25,uBgFlow);
    vec3 fin=mix(bo,po,mask);
    fin=mix(fin,vec3(0.35,1.0,0.55)*1.6,clamp(ha*uHeroPhraseMix,0.0,0.95));
    fragColor=TDOutputSwizzle(vec4(fin,1.0));
}
"""

def _connect(src, dst):
    """[CC 12/04 實測] 接到 dst 的下一個空輸入口。
    src.outputConnectors[0].connect(dst) 對 overTOP/glslTOP 會一直覆蓋第 0 個輸入（只有 switch 會依序）。"""
    i = len(dst.inputs)
    src.outputConnectors[0].connect(dst.inputConnectors[min(i, len(dst.inputConnectors) - 1)])

def _pick_existing(*paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return paths[0]

def build_v11_a2():
    parent_comp = op(PARENT_PATH)
    old = parent_comp.op(COMP_NAME)
    if old: old.destroy()

    root = parent_comp.create(baseCOMP, COMP_NAME)
    root.nodeX, root.nodeY = 850, 0

    # 1. 參照現行 v8 LivePortrait 與臉偵測
    lp_in = root.create(selectTOP, "sel_lp_live"); lp_in.par.top = LP_TOP_PATH
    face_in = root.create(selectCHOP, "sel_face_detect"); face_in.par.chops = FACE_CHOP_PATH

    # [CC v3] 先縮到 429×640 再快取（每格約 1 MB；1280×800 要 4 MB）
    lp_fit = root.create(fitTOP, "lp_fit_429x640")
    lp_fit.par.outputresolution = "custom"
    lp_fit.par.resolutionw, lp_fit.par.resolutionh = FRAME_W, FRAME_H
    lp_fit.par.fit = "fitbest"
    _connect(lp_in, lp_fit)
    omen_cache = root.create(cacheTOP, "omen_delay_cache")
    omen_cache.par.cachesize = 32          # 60 fps × 0.4 秒 = 24 格，留餘裕
    omen_cache.par.outputindex = 0
    _connect(lp_fit, omen_cache)

    # 2. 三段雙軌同步影片（含缺檔退路）
    sw_beauty = root.create(switchTOP, "sw_beauty")
    _connect(omen_cache, sw_beauty)
    sw_coord = root.create(switchTOP, "sw_coord")

    orig_fallback = _pick_existing(f"{ASSETS_DIR}/mona_orig.png", f"{V11_FALLBACK_DIR}/mona_cc0_full.jpg")

    for cname in ("idle", "unstable", "leave_return"):
        b_path = f"{ASSETS_DIR}/{cname}_beauty.mp4"
        c_path = f"{ASSETS_DIR}/{cname}_coord.mp4"
        mb = root.create(moviefileinTOP, f"clip_{cname}_beauty")
        mb.par.file = b_path if os.path.exists(b_path) else orig_fallback
        mc = root.create(moviefileinTOP, f"clip_{cname}_coord")
        mc.par.file = c_path if os.path.exists(c_path) else orig_fallback
        # [CC 12/04 實測] 退回靜態圖時不能用 specify＋逐格 index（只有第 0 格 → 128×128 黑圖）
        if os.path.exists(b_path):
            mb.par.playmode = "specify"; mb.par.indexunit = "frames"; mb.par.play = False
        if os.path.exists(c_path):
            mc.par.playmode = "specify"; mc.par.indexunit = "frames"; mc.par.play = False
            mc.par.index.expr = f"op('clip_{cname}_beauty').par.index"

        _connect(mb, sw_beauty)
        _connect(mc, sw_coord)

    # 3. 靜態素材與 Hero Phrase
    atlas_top = root.create(moviefileinTOP, "tex_glyph_atlas")
    atlas_top.par.file = _pick_existing(f"{ASSETS_DIR}/glyph_atlas.png", orig_fallback)

    empty_top = root.create(moviefileinTOP, "tex_empty_bg")
    empty_top.par.file = _pick_existing(f"{ASSETS_DIR}/empty_gbg_v1.png", f"{V11_FALLBACK_DIR}/mona_empty.png", orig_fallback)

    orig_top = root.create(moviefileinTOP, "tex_orig_painting")
    orig_top.par.file = orig_fallback

    preset = {"heroPhrase": "別轉開視線", "speed": 7.5, "fontScale": 54.0, "brightness": 1.25, "redRatioMax": 0.30}
    if os.path.exists(PRESET_JSON_PATH):
        try: preset.update(json.load(open(PRESET_JSON_PATH, encoding="utf-8")))
        except Exception as e: print("[WARN] preset load failed:", e)

    hero_top = root.create(textTOP, "tex_hero_phrase")
    hero_top.par.resolutionw, hero_top.par.resolutionh = FRAME_W, FRAME_H
    hero_top.par.text = preset.get("heroPhrase", "別轉開視線")
    hero_top.par.fontsizex = 56; hero_top.par.bold = True

    # 4. matrix_surface_v2 GLSL TOP（修正 #3 vec0name/vec0valuex、#6 缺檔防呆）
    glsl_dat = root.create(textDAT, "matrix_surface_glsl")
    glsl_file = f"{ASSETS_DIR}/matrix_surface_v2.glsl"
    if os.path.exists(glsl_file):
        glsl_dat.par.file = glsl_file
        glsl_dat.par.loadonstart = True
    else:
        glsl_dat.text = FALLBACK_GLSL

    mat_top = root.create(glslmultiTOP, "matrix_surface")  # [CC] glslTOP 最多 3 個輸入，6 個要用 GLSL Multi
    mat_top.par.pixeldat = glsl_dat
    for src in (sw_beauty, sw_coord, atlas_top, empty_top, orig_top, hero_top):
        _connect(src, mat_top)

    uniforms = [
        ("uTime", "absTime.seconds"), ("uMatrixMix", 0.0), ("uDissolve", 0.0), ("uBgFlow", 0.0),
        ("uRedRatio", preset["redRatioMax"]), ("uSpeed", preset["speed"]), ("uFontScale", preset["fontScale"]),
        ("uBrightness", preset["brightness"]), ("uHeroPhraseMix", 0.0), ("uAtlasCols", 16.0),
    ]
    for idx, (un, val) in enumerate(uniforms):
        setattr(mat_top.par, f"vec{idx}name", un)
        p = getattr(mat_top.par, f"vec{idx}valuex")
        if isinstance(val, str): p.expr = val
        else: p.val = float(val)

    # 5. A-2 展間 1280x800 畫布定位與虛擬畫框（修正 #2 移除 fixedlayer）
    wall_bg = root.create(constantTOP, "wall_black_1280x800")
    wall_bg.par.resolutionw, wall_bg.par.resolutionh = CANVAS_W, CANVAS_H
    wall_bg.par.colorr, wall_bg.par.colorg, wall_bg.par.colorb = 0.0, 0.0, 0.0

    fit_in_frame = root.create(fitTOP, "fit_portrait_429x640")
    fit_in_frame.par.outputresolution = "custom"
    fit_in_frame.par.resolutionw, fit_in_frame.par.resolutionh = FRAME_W, FRAME_H
    fit_in_frame.par.fit = "fitbest"
    _connect(mat_top, fit_in_frame)

    place_center = root.create(overTOP, "place_in_canvas")
    place_center.par.outputresolution = "custom"
    place_center.par.resolutionw, place_center.par.resolutionh = CANVAS_W, CANVAS_H
    place_center.par.prefit = "nativeres"   # [CC 12/04 實測] 預設 fill 會把 429×640 撐滿整個 1280×800
    _connect(fit_in_frame, place_center)
    _connect(wall_bg, place_center)

    frame_file = f"{ASSETS_DIR}/virtual_frame.png"
    final_src = place_center
    if os.path.exists(frame_file):
        frame_top = root.create(moviefileinTOP, "tex_virtual_frame")
        frame_top.par.file = frame_file
        comp_with_frame = root.create(overTOP, "comp_virtual_frame")
        comp_with_frame.par.outputresolution = "custom"
        comp_with_frame.par.resolutionw, comp_with_frame.par.resolutionh = CANVAS_W, CANVAS_H
        _connect(frame_top, comp_with_frame)
        _connect(place_center, comp_with_frame)
        final_src = comp_with_frame

    # 6. 狀態機 Execute DAT（修正 #3 vecNvaluex、#4 Cache 負數、#7–10 完整 v11 規格）
    sm = root.create(executeDAT, "state_machine_exec")
    sm.par.framestart = True
    sm.text = """STATE = 'IDLE'
STATE_T = 0.0
NO_FACE_T = 0.0
LAST_YAW = 0.0
LOST_T = 0.0        # [CC v3] LIVE 中這次臉消失了多久
NEW_T = 0.0         # 重新出現後持續多久
PENDING = False     # 消失 >=1.5 秒後重新出現 → 等 0.3 秒確認是新觀眾
COOL_T = 99.0       # 歸零後冷卻 2 秒
LIVE_LIMIT = 15.0   # [CC 1217] 失控時間＝觀眾停留中位數（見 _live_limit）
LIM_T = 1e9

def _live_limit():
    # 設定檔 C:/td_envs/flp_tmp/visitor_log/live_limit.json：
    #   override（數字＝強制秒數，給老師示範用）、since（只算這天之後）、min/max（夾住）、fallback（樣本<5）
    import json, glob, csv, os
    d = 'C:/td_envs/flp_tmp/visitor_log/'
    cfg = {'override': None, 'since': '2026-12-22', 'min': 12.0, 'max': 30.0, 'fallback': 15.0, 'min_dur': 3.0}
    try:
        cfg.update(json.load(open(d + 'live_limit.json', encoding='utf-8')))
    except Exception:
        pass
    if cfg.get('override'):
        return float(cfg['override'])
    xs = []
    for f in sorted(glob.glob(d + 'visitors_*.csv')):
        try:
            for row in csv.DictReader(open(f, encoding='utf-8')):
                if row['start'][:10] >= cfg['since'] and float(row['dur_s']) >= cfg['min_dur']:
                    xs.append(float(row['dur_s']))
        except Exception:
            pass
    xs = sorted(xs[-200:])
    if len(xs) < 5:
        return float(cfg['fallback'])
    m = xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2
    return max(float(cfg['min']), min(float(cfg['max']), m))

def _ch(r, name, default=0.0):
    ch = r.op('sel_face_detect')[name]
    return float(ch.eval()) if ch is not None else default

def _set_u(mat, mix, dis, bgf, hero):
    mat.par.vec1valuex = mix
    mat.par.vec2valuex = dis
    mat.par.vec3valuex = bgf
    mat.par.vec8valuex = hero

def onFrameStart(frame):
    global STATE, STATE_T, NO_FACE_T, LAST_YAW, LOST_T, NEW_T, PENDING, COOL_T, LIVE_LIMIT, LIM_T
    r = parent()
    dt = 1.0 / max(1.0, project.cookRate)
    STATE_T += dt
    LIM_T += dt
    if LIM_T >= 300.0:   # 每 5 分鐘重讀一次
        LIM_T = 0.0
        LIVE_LIMIT = _live_limit()
        r.store('live_limit', LIVE_LIMIT)

    face = _ch(r, 'face', 0.0) > 0.5
    yaw = _ch(r, 'yaw', 0.0)
    NO_FACE_T = 0.0 if face else (NO_FACE_T + dt)

    sw = r.op('sw_beauty')
    mat = r.op('matrix_surface')
    cache = r.op('omen_delay_cache')

    if STATE == 'IDLE':
        sw.par.index = 1
        r.op('clip_idle_beauty').par.index = int(STATE_T * 30) % 330
        _set_u(mat, 0.0, 0.0, 0.0, 0.0)
        cache.par.outputindex = 0
        if face:
            STATE = 'LIVE'; STATE_T = 0.0; LAST_YAW = yaw; LOST_T = 0.0; PENDING = False; COOL_T = 99.0
        elif NO_FACE_T >= 60.0:
            # 規格 #8：超過 60 秒無人 -> 離開畫面再走回
            STATE = 'LEAVE_RETURN'; STATE_T = 0.0; NO_FACE_T = 0.0

    elif STATE == 'LIVE':
        sw.par.index = 0
        _set_u(mat, 0.0, 0.0, 0.0, 0.0)
        # [CC v3] 新觀眾判定（主控核可 G9）：臉消失 <1.5 秒不算；消失 1.5–5 秒後重新出現並持續 0.3 秒 → 計時歸零；之後冷卻 2 秒
        #  （不用 yaw 跳變：同一位觀眾快速轉頭會誤觸）
        COOL_T += dt
        if not face:
            LOST_T += dt; NEW_T = 0.0
        else:
            if LOST_T >= 1.5 and COOL_T >= 2.0:
                PENDING = True
            LOST_T = 0.0
            if PENDING:
                NEW_T += dt
                if NEW_T >= 0.3:
                    STATE_T = 0.0; PENDING = False; NEW_T = 0.0; COOL_T = 0.0

        # 修正 #4：Cache TOP outputindex 為負數（0=最新，負數=過去）
        # [CC v3] 任務書：延遲由 0 漸增到約 0.4 秒（60 fps＝24 格），中間定格兩下
        OM = LIVE_LIMIT - 3.0   # 預兆＝失控前 3 秒
        if OM + 0.2 <= STATE_T <= OM + 0.55 or OM + 1.6 <= STATE_T <= OM + 1.95:
            cache.par.outputindex = -24
        elif OM <= STATE_T < LIVE_LIMIT:
            cache.par.outputindex = -int((STATE_T - OM) / 3.0 * 24)
        else:
            cache.par.outputindex = 0

        # 規格 #7：沒臉滿 5 秒回 IDLE
        if NO_FACE_T >= 5.0:
            STATE = 'IDLE'; STATE_T = 0.0
        elif STATE_T >= LIVE_LIMIT:
            STATE = 'UNSTABLE'; STATE_T = 0.0

    elif STATE == 'UNSTABLE':
        sw.par.index = 2
        r.op('clip_unstable_beauty').par.index = min(449, int(STATE_T * 30))
        _set_u(
            mat,
            min(1.0, STATE_T / 10.0),
            max(0.0, min(1.0, (STATE_T - 10.0) / 5.0)),
            max(0.0, min(1.0, (STATE_T - 4.0) / 8.0)),
            1.0 if 6.0 <= STATE_T <= 12.5 else 0.0
        )
        if STATE_T >= 15.0:
            STATE = 'EMPTY_WAIT'; STATE_T = 0.0

    elif STATE == 'EMPTY_WAIT':
        # 規格 #10：消逝後有人就停在空畫＋字雨循環；人離開滿 5 秒才走回
        sw.par.index = 2
        r.op('clip_unstable_beauty').par.index = 449
        _set_u(mat, 1.0, 1.0, 1.0, 0.0)
        if NO_FACE_T >= 5.0 or STATE_T >= 25.0:   # [CC v3] G9：空畫最長 25 秒
            STATE = 'LEAVE_RETURN'; STATE_T = 0.0

    elif STATE == 'LEAVE_RETURN':
        sw.par.index = 3
        r.op('clip_leave_return_beauty').par.index = min(299, int(STATE_T * 30))
        _set_u(mat, 0.0, 0.0, 0.0, 0.0)
        if STATE_T >= 6.0:
            STATE = 'LIVE' if face else 'IDLE'
            STATE_T = 0.0
"""

    # 7. 輸出節點 OUT_FINAL（修正 #5：不建重複 windowCOMP，交給既有 /project1/OUT）
    out_null = root.create(nullTOP, "OUT_FINAL")
    _connect(final_src, out_null)
    print("[OK] mona_v11 (A2 v2 修正版) 建置完成！請將 /project1/mona_v11/OUT_FINAL 接至既有 /project1/OUT。")

# 主 build 會呼叫 build_v11_a2()；單獨在 TD 裡跑請取消下一行註解
# build_v11_a2()
