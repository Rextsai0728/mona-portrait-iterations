# popout_render.py — 破框待機片段渲染（《框界視域》LivePortrait）
# 主控 Claude 網頁版 2026-12-03。任務書：專案 docs/_TASK_v9_Blender破框待機.md
#
# 用法（Windows，Blender 4.2 以上）：
#   blender -b -P popout_render.py -- --name mona --act lonely ^
#       --assets C:/td_envs/flp_tmp/popout_assets/mona ^
#       --plan   C:/td_envs/flp_tmp/popout_assets/popout_plan.csv ^
#       --out    C:/td_envs/flp_tmp/popout_clips
# 選項：
#   --frames 1,85,180   只渲染這幾格成 PNG（快速檢查用）
#   --scale 50          解析度百分比（預覽用；正式一律 100）
#   --engine eevee|cycles  預設 eevee；沒有 GPU 的環境用 cycles
#   --nomask            unstable 不輸出遮罩片段
#
# [CC] 本機版（Claude Code 12/03）：支援 <name>_box.json（畫只佔畫布中間、左右黑邊），框圍在畫外、第 1 格牆全黑框藏起來
# 素材（--assets 資料夾，三張都是 1280x800，和原畫同一張畫布）：
#   <name>_bg.png     頭挖掉、補好背景的乾淨背景
#   <name>_head.png   只有頭＋頭髮＋脖子，RGBA，背景透明
#   <name>_depth.png  頭部深度（灰階，越亮越近）
#
# 輸出：<out>/<name>_<act>.mp4（unstable 另外輸出 <name>_unstable_mask.mp4，白＝看得到的頭）
#
# 設計重點：
#   * 第 1 格和最後一格＝原畫（頭在原位、浮雕深度 0、影子 0）→ 循環無縫、可和 LivePortrait 交叉淡化
#   * 畫和頭都用 Emission＋Standard 色彩轉換 → 顏色和原圖一模一樣（不會被 AgX/Filmic 改色）
#   * 脖子底部權重 0、下巴以上權重 1（Hook 修改器）→ 頭探出時脖子拉長，不會斷開
#   * 動作每一格都烘成關鍵影格（含 unstable 的抖動），不靠 F-Curve 修改器 → 首尾保證相同

import bpy, sys, os, csv, math, argparse, zlib
import numpy as np

W_PX, H_PX = 1280, 800
U = 1000.0                      # 1 個 Blender 單位 = 1000 px
W, H = W_PX / U, H_PX / U       # 畫面 1.28 x 0.8 單位
LENS, SENSOR = 50.0, 36.0
CAM_D = (W / 2) / (SENSOR / 2 / LENS)   # 攝影機距離：z=0 平面剛好填滿畫面
FPS, SECONDS = 30, 6.0
NF = int(FPS * SECONDS)          # 180 格
FRAME_W_PX, FRAME_DEPTH = 48, 0.05
DISP_MAX = 0.06                  # 浮雕最大深度（單位），探到最遠時才出現
NECK_FRAC = 0.30                 # 遮罩高度的最下面 30% 是「脖子漸層」（權重 0→1）
PAINT_FRAC = 0.66                # 鏡頭退到最遠時，畫（含框）佔畫面高度的比例 → 外圍露出牆，頭才有空間探出去
CAM_FAR = CAM_D / PAINT_FRAC
SCREEN_MARGIN = 0.012            # 頭最多到畫面邊緣內 12 px（不准飛出畫面）
# [CC] 互動畫面＝原畫等比縮到高 800、置中、左右黑邊 → 畫只佔畫布中間。由 <name>_box.json 讀入（沒有就＝整張畫布）
PAINT_L, PAINT_R = -W / 2, W / 2


# ---------------------------------------------------------------- 參數
def parse_args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--name', required=True)
    p.add_argument('--act', choices=['lonely', 'unstable'], required=True)
    p.add_argument('--assets', required=True)
    p.add_argument('--plan', default='')
    p.add_argument('--out', required=True)
    p.add_argument('--frames', default='')
    p.add_argument('--scale', type=int, default=100)
    p.add_argument('--engine', choices=['eevee', 'cycles'], default='eevee')
    p.add_argument('--nomask', action='store_true')
    p.add_argument('--paint_frac', type=float, default=0.0, help='[CC] 鏡頭退最遠時畫佔畫面高度（0＝用預設 PAINT_FRAC）')
    return p.parse_args(argv)


DEFAULTS = {  # csv 沒有這張畫時用（= Mona 的設計）
    'lonely':   dict(exit_edge='top', peak_s=2.8, forward_z=0.30, yaw_deg=-12, roll_deg=4,
                     shift_x_px=0, shift_y_px=-120, jitter=0.05, frame_style='dark_wood', light_side='left'),
    'unstable': dict(exit_edge='top', peak_s=2.4, forward_z=0.60, yaw_deg=20, roll_deg=-10,
                     shift_x_px=40, shift_y_px=-260, jitter=0.80, frame_style='dark_wood', light_side='left'),
}
NUM = ['peak_s', 'forward_z', 'yaw_deg', 'roll_deg', 'shift_x_px', 'shift_y_px', 'jitter']


def load_plan(path, name, act):
    row = dict(DEFAULTS[act])
    src = '預設值（Mona）'
    if path and os.path.exists(path):
        with open(path, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                if r.get('name', '').strip() == name and r.get('act', '').strip() == act:
                    row.update({k: r[k].strip() for k in row if r.get(k, '').strip()})
                    src = os.path.basename(path)
    for k in NUM:
        row[k] = float(row[k])
    # 安全限制（和 Gemini 指令相同；超出就夾住並印警告）
    lim = dict(yaw_deg=25, roll_deg=15, shift=200 if act == 'lonely' else 300)
    for k, m in (('yaw_deg', lim['yaw_deg']), ('roll_deg', lim['roll_deg']),
                 ('shift_x_px', lim['shift']), ('shift_y_px', lim['shift'])):
        if abs(row[k]) > m:
            print(f'[popout] 警告：{k}={row[k]} 超出 ±{m}，已夾住')
            row[k] = max(-m, min(m, row[k]))
    row['peak_s'] = max(2.0, min(3.5, row['peak_s']))
    print(f'[popout] {name}/{act} 參數來源：{src} → {row}')
    return row


# ---------------------------------------------------------------- 動作（每格烘焙）
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def build_motion(p, act, name, ms):
    """每格的頭部姿勢＋攝影機距離。時間軸（6 秒）：
       0.0–0.2 全螢幕原畫 → 0.2–1.2 鏡頭後退露出畫框 → 1.0–peak 頭探出 → 停留（張望/失控）
       → 頭在 4.9 秒前退回 → 4.9–5.8 鏡頭推回全螢幕 → 5.8–6.0 原畫（＝第 1 格）"""
    t = np.arange(NF + 1) / FPS
    peak = p['peak_s']
    hold_end = min(peak + (1.6 if act == 'lonely' else 1.2), 4.2)
    back = 4.9
    env = smoothstep(1.0, peak, t) * (1 - smoothstep(hold_end, back, t))
    cam_env = smoothstep(0.2, 1.2, t) * (1 - smoothstep(4.9, 5.8, t))
    cam_z = CAM_D + (CAM_FAR - CAM_D) * cam_env

    yaw = np.radians(p['yaw_deg']) * env
    if act == 'lonely':                            # 左右張望：到最遠後擺頭一來一回
        look = np.where(t > peak, np.cos(2 * np.pi * (t - peak) / 2.4), 1.0)
        yaw = yaw * look
    roll = np.radians(p['roll_deg']) * env
    x = p['shift_x_px'] / U * env
    y = -p['shift_y_px'] / U * env                 # csv 往上為負 → Blender y 往上為正
    z = p['forward_z'] * env

    if p['jitter'] > 0:                            # 抖動：多個正弦疊加（固定種子 → 每次渲染一樣）
        rng = np.random.default_rng(zlib.crc32(f'{name}/{act}'.encode('utf-8')))
        def noise(amp, f_lo, f_hi):
            s_ = np.zeros_like(t)
            for _ in range(4):
                f = rng.uniform(f_lo, f_hi)
                s_ += np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi))
            return amp * s_ / 4 * env
        j = p['jitter']
        hi = act == 'unstable'
        yaw += noise(np.radians(8) * j, 3 if hi else 0.5, 7 if hi else 1.5)
        roll += noise(np.radians(6) * j, 3 if hi else 0.5, 7 if hi else 1.5)
        x += noise(0.030 * j, 2, 6)
        y += noise(0.030 * j, 2, 6)
        z += noise(0.05 * j if hi else 0.0, 2, 5)

    # 頭不准飛出畫面：把頭的外框（頂、左、右）投影到螢幕，超過就把位移往回拉
    px, py = ms['piv_w']
    top_w, l_w, r_w = ms['top_w'], ms['left_w'], ms['right_w']
    pad = 0.04                                     # 轉頭/歪頭造成的額外範圍
    clamped = 0
    for i in range(len(t)):
        dz = cam_z[i] - z[i]
        if dz <= 0.05:
            continue
        k = cam_z[i] / dz                          # 透視放大倍率（相對於 z=0）
        half_h = H / 2 * cam_z[i] / CAM_D - SCREEN_MARGIN * cam_z[i] / CAM_D
        half_w = W / 2 * cam_z[i] / CAM_D - SCREEN_MARGIN * cam_z[i] / CAM_D
        # 世界座標中「螢幕邊」換算回頭所在深度：y_top_world <= half_h / k
        y_max = half_h / k - (top_w - py) - pad - py
        if y[i] > y_max:
            y[i] = y_max; clamped += 1
        x_max = half_w / k - (r_w - px) - pad - px
        x_min = -half_w / k - (l_w - px) + pad - px
        if x[i] > x_max:
            x[i] = x_max; clamped += 1
        if x[i] < x_min:
            x[i] = x_min; clamped += 1
    # 夾住後的位移乘回 env，確保首尾為 0（第 1 格＝原畫）
    edge = env < 1e-6
    x[edge] = 0; y[edge] = 0
    if clamped:
        print(f'[popout] 有 {clamped} 格的位移被拉回，避免頭飛出畫面')

    # 破框量：頭頂超過畫框內緣多少（以螢幕像素計）
    inner = H / 2                                   # [CC] 框在畫外面，內緣＝畫的上緣
    best = 0.0
    for i in range(len(t)):
        dz = cam_z[i] - z[i]
        head_top_s = (top_w + y[i]) * cam_z[i] / dz          # 頭頂在「攝影機看到的 z=0 平面」的位置
        frame_s = inner                                      # 畫框內緣在 z=0
        px_per_unit = H_PX / (H * cam_z[i] / CAM_D)          # 這一格每單位幾個螢幕像素
        best = max(best, (head_top_s - frame_s) * px_per_unit)
        hl = (l_w + x[i]) * cam_z[i] / dz; hr = (r_w + x[i]) * cam_z[i] / dz
        best = max(best, (PAINT_L - hl) * px_per_unit, (hr - PAINT_R) * px_per_unit)   # [CC] 左右也以畫的邊為準
    print(f'[popout] 破框量（頭超出畫框內緣的最大值）≈ {best:.0f} px')
    ip = int(np.argmax(env)); print(f'[popout] 峰值第 {ip} 格：x={x[ip]:.3f} y={y[ip]:.3f} z={z[ip]:.3f} cam_z={cam_z[ip]:.3f} l_w={l_w:.3f} r_w={r_w:.3f} piv={px:.3f},{py:.3f} PAINT={PAINT_L:.3f},{PAINT_R:.3f}')   # [CC] 除錯
    return dict(t=t, env=env, x=x, y=y, z=z, yaw=yaw, roll=roll, cam_z=cam_z, popout_px=best)


# ---------------------------------------------------------------- 場景
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def load_img(path, noncolor=False):
    if not os.path.exists(path):
        raise FileNotFoundError(f'[popout] 找不到素材：{path}')
    img = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    return img


def make_grid(name, nx=320, ny=200):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=nx, y_subdivisions=ny, size=1, calc_uvs=True)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (W, H, 1)
    bpy.ops.object.transform_apply(scale=True)
    return ob


def emission_mat(name, img, alpha_from_img=False, color=None, opacity_key=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = 1.0
    if img is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        tex.interpolation = 'Closest' if not alpha_from_img else 'Linear'
        tex.extension = 'CLIP'
    if color is not None:
        em.inputs['Color'].default_value = (*color, 1)
    elif img is not None:
        nt.links.new(tex.outputs['Color'], em.inputs['Color'])
    if alpha_from_img or opacity_key:
        tr = nt.nodes.new('ShaderNodeBsdfTransparent')
        mix = nt.nodes.new('ShaderNodeMixShader')
        a = tex.outputs['Alpha']
        if opacity_key:
            mul = nt.nodes.new('ShaderNodeMath')
            mul.operation = 'MULTIPLY'
            mul.name = 'opacity'
            mul.inputs[1].default_value = 0.0
            nt.links.new(a, mul.inputs[0])
            a = mul.outputs[0]
        nt.links.new(a, mix.inputs['Fac'])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs['Surface'])
        if hasattr(m, 'surface_render_method'):
            m.surface_render_method = 'BLENDED'
        else:
            m.blend_method = 'BLEND'
    else:
        nt.links.new(em.outputs[0], out.inputs['Surface'])
    return m


def frame_mat(style):
    m = bpy.data.materials.new('frame_' + style)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    col, metal, rough = {
        'gold': ((0.80, 0.56, 0.20), 1.0, 0.35),
        'dark_wood': ((0.12, 0.06, 0.03), 0.0, 0.55),
        'black': ((0.02, 0.02, 0.02), 0.0, 0.40),
    }.get(style, ((0.12, 0.06, 0.03), 0.0, 0.55))
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    return m


def add_frame(mat):
    fw = FRAME_W_PX / U
    pw, pc = PAINT_R - PAINT_L, (PAINT_L + PAINT_R) / 2      # [CC] 框圍在畫的外面（第 1 格互動畫面沒有框 → 框不能蓋到畫）
    bars = [  # (中心 x, 中心 y, 寬, 高)
        (pc, H / 2 + fw / 2, pw + 2 * fw, fw), (pc, -H / 2 - fw / 2, pw + 2 * fw, fw),
        (PAINT_L - fw / 2, 0, fw, H), (PAINT_R + fw / 2, 0, fw, H)]
    obs = []
    for i, (cx, cy, bw, bh) in enumerate(bars):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, FRAME_DEPTH / 2))
        ob = bpy.context.active_object
        ob.name = f'frame_{i}'
        ob.scale = (bw, bh, FRAME_DEPTH)
        bpy.ops.object.transform_apply(scale=True)
        bev = ob.modifiers.new('bevel', 'BEVEL')
        bev.width, bev.segments = 0.006, 3
        ob.data.materials.append(mat)
        obs.append(ob)
    return obs                                              # [CC] bake 要動畫它們


def mask_stats(head_img):
    """從頭部 alpha 找：頭的中心（轉動支點）、脖子底部、下巴高度。單位：像素。"""
    w, h = head_img.size
    a = np.array(head_img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 3]  # 第 0 列＝畫面最上面
    ys, xs = np.nonzero(a > 0.5)
    if len(ys) == 0:
        raise ValueError('[popout] head.png 的 alpha 全空，遮罩做壞了')
    top, bot = ys.min(), ys.max()
    hh = bot - top
    neck_top = bot - NECK_FRAC * hh
    rows = (ys > top) & (ys < top + 0.6 * hh)          # 頭的上 60%（不含脖子）算水平中心
    cx = xs[rows].mean() if rows.any() else xs.mean()
    cy = top + 0.45 * hh
    sx, sy = W_PX / w, H_PX / h
    piv_w = px_to_world(cx * sx, cy * sy)
    return dict(top=top, bot=bot, neck_top=neck_top, cx=cx, cy=cy, scale_x=sx, scale_y=sy, piv_w=piv_w,
                top_w=px_to_world(0, top * sy)[1],
                left_w=px_to_world(xs.min() * sx, 0)[0], right_w=px_to_world(xs.max() * sx, 0)[0])


def px_to_world(px, py):
    return (px / W_PX - 0.5) * W, (0.5 - py / H_PX) * H


def add_hook(ob, empty, ms):
    """脖子底部權重 0 → 下巴以上權重 1。"""
    vg = ob.vertex_groups.new(name='hookw')
    bot_w = px_to_world(0, ms['bot'] * ms['scale_y'])[1]
    top_w = px_to_world(0, ms['neck_top'] * ms['scale_y'])[1]
    for v in ob.data.vertices:
        y = v.co.y
        wgt = float(smoothstep(bot_w, top_w, y))       # y 越高權重越大
        if wgt > 0:
            vg.add([v.index], wgt, 'REPLACE')
    mod = ob.modifiers.new('hook', 'HOOK')
    mod.object = empty
    mod.vertex_group = 'hookw'
    bpy.context.view_layer.update()
    mod.matrix_inverse = empty.matrix_world.inverted()
    return mod


def setup_render(scene, engine, scale):
    scene.render.resolution_x, scene.render.resolution_y = W_PX, H_PX
    scene.render.resolution_percentage = scale
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, NF
    scene.render.dither_intensity = 0.0
    scene.render.filter_size = 0.5
    scene.view_settings.view_transform = 'Standard'   # 關鍵：不要 AgX/Filmic，顏色才會和原圖一樣
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.display_settings.display_device = 'sRGB'
    if engine == 'eevee':
        ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
        scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in ids else 'BLENDER_EEVEE'
        scene.eevee.taa_render_samples = 32
        if hasattr(scene.eevee, 'use_shadows'):
            scene.eevee.use_shadows = True
    else:
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = 16
        scene.cycles.use_denoising = False
    w = bpy.data.worlds.new('world')
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.02, 0.02, 0.025, 1)
    scene.world = w


def build_scene(a, p):
    scene = reset_scene()
    setup_render(scene, a.engine, a.scale)
    d = a.assets
    bg = load_img(os.path.join(d, f'{a.name}_bg.png'))
    head = load_img(os.path.join(d, f'{a.name}_head.png'))
    depth = load_img(os.path.join(d, f'{a.name}_depth.png'), noncolor=True)
    ms = mask_stats(head)
    global PAINT_L, PAINT_R                                 # [CC]
    bj = os.path.join(d, f'{a.name}_box.json')
    if os.path.exists(bj):
        import json
        box = json.load(open(bj, encoding='utf-8'))
        PAINT_L = px_to_world(box['paint_x0'], 0)[0]
        PAINT_R = px_to_world(box['paint_x1'], 0)[0]
        if 'neck_frac' in box:                              # [CC] 每張畫自己的「脖子漸層」比例（只在下巴以下拉長）
            global NECK_FRAC
            NECK_FRAC = float(box['neck_frac'])
            ms.update(mask_stats(head))
            print(f'[popout] NECK_FRAC = {NECK_FRAC:.3f}（下巴以下）')
        print(f"[popout] 畫的範圍 x={box['paint_x0']}..{box['paint_x1']} px（畫布 {W_PX}）")

    # 攝影機
    cam_data = bpy.data.cameras.new('cam')
    cam_data.lens, cam_data.sensor_width, cam_data.sensor_fit = LENS, SENSOR, 'HORIZONTAL'
    cam_data.clip_start, cam_data.clip_end = 0.01, 10
    cam = bpy.data.objects.new('cam', cam_data)
    cam.location = (0, 0, CAM_D)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # 背景板（z=0）
    bg_ob = make_grid('bg', 1, 1)
    # [CC] 背景板只留畫的寬度（左右黑邊不是畫的一部分；鏡頭後退時那裡要露出牆）
    for v in bg_ob.data.vertices:
        v.co.x = PAINT_L if v.co.x < 0 else PAINT_R
    u0, u1 = (PAINT_L / W + 0.5), (PAINT_R / W + 0.5)
    for loop in bg_ob.data.loops:
        uv = bg_ob.data.uv_layers.active.data[loop.index].uv
        uv.x = u0 + uv.x * (u1 - u0)
    bg_ob.data.materials.append(emission_mat('bg', bg))

    # 頭的支點（Empty）
    cx, cy = px_to_world(ms['cx'] * ms['scale_x'], ms['cy'] * ms['scale_y'])
    piv = bpy.data.objects.new('head_pivot', None)
    piv.location = (cx, cy, 0)
    scene.collection.objects.link(piv)
    shp = bpy.data.objects.new('shadow_pivot', None)
    shp.location = (cx, cy, 0)
    scene.collection.objects.link(shp)

    # 頭部板：浮雕（Displace，強度隨動作）→ Hook
    hd = make_grid('head')
    hd.location.z = 0.001
    tex = bpy.data.textures.new('depth', 'IMAGE')
    tex.image = depth
    disp = hd.modifiers.new('relief', 'DISPLACE')
    disp.texture, disp.texture_coords, disp.direction = tex, 'UV', 'Z'
    disp.mid_level, disp.strength = 0.0, 0.0
    add_hook(hd, piv, ms)
    hd.data.materials.append(emission_mat('head', head, alpha_from_img=True))
    for poly in hd.data.polygons:
        poly.use_smooth = True

    # 假影子：頭的剪影，貼在背景上（z 很小），往燈的反方向偏
    sd = make_grid('shadow', 160, 100)
    sd.location.z = 0.0005
    add_hook(sd, shp, ms)
    smat = emission_mat('shadow', head, color=(0, 0, 0), opacity_key=True)
    sd.data.materials.append(smat)
    sd.visible_shadow = False
    bg_ob.visible_shadow = False

    # 牆（鏡頭後退時露出來，頭會從畫框探到牆前面）
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -0.003))
    wall = bpy.context.active_object
    wall.name = 'wall'
    wall.scale = (W * 4, H * 4, 1)
    wm = bpy.data.materials.new('wall')
    wm.use_nodes = True
    wm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.018, 0.017, 0.02, 1)
    wm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9
    bsdf = wm.node_tree.nodes['Principled BSDF']
    for nm in ('Specular IOR Level', 'Specular'):           # [CC] 牆一開始要是純黑（跟互動畫面的黑邊一樣）→ 不要反光
        if nm in bsdf.inputs:
            bsdf.inputs[nm].default_value = 0.0
    wall.data.materials.append(wm)

    # 畫框與燈
    frames_ob = add_frame(frame_mat(p['frame_style']))     # [CC]
    side = -1 if p['light_side'] == 'left' else 1
    ld = bpy.data.lights.new('key', 'AREA')
    ld.energy, ld.size = 40, 0.6
    lo = bpy.data.objects.new('key', ld)
    lo.location = (side * 0.9, 0.7, 1.1)
    scene.collection.objects.link(lo)
    con = lo.constraints.new('TRACK_TO')
    con.target = bg_ob
    return scene, dict(piv=piv, shp=shp, disp=disp, smat=smat, side=side, ms=ms,
                       head=hd, bg=bg_ob, shadow=sd, cam=cam, wall=wall, frames=frames_ob, wallmat=wm)


def bake(scene, rig, m):
    piv, shp, disp, side = rig['piv'], rig['shp'], rig['disp'], rig['side']
    op_node = rig['smat'].node_tree.nodes['opacity']
    base = piv.location.copy()
    for i in range(NF + 1):
        f = i + 1
        piv.location = (base.x + m['x'][i], base.y + m['y'][i], m['z'][i])
        piv.rotation_euler = (0, m['yaw'][i], m['roll'][i])
        piv.keyframe_insert('location', frame=f)
        piv.keyframe_insert('rotation_euler', frame=f)
        z = max(m['z'][i], 0)
        shp.location = (base.x + m['x'][i] - side * 0.35 * z, base.y + m['y'][i] - 0.25 * z, 0)
        shp.rotation_euler = (0, 0, m['roll'][i])
        shp.keyframe_insert('location', frame=f)
        shp.keyframe_insert('rotation_euler', frame=f)
        disp.strength = DISP_MAX * float(m['env'][i])
        disp.keyframe_insert('strength', frame=f)
        op_node.inputs[1].default_value = float(min(0.55, z * 1.5))
        op_node.inputs[1].keyframe_insert('default_value', frame=f)
        rig['cam'].location = (0, 0, float(m['cam_z'][i]))
        rig['cam'].keyframe_insert('location', frame=f)
        back = float(np.clip((m['cam_z'][i] - CAM_D) / max(1e-6, CAM_FAR - CAM_D), 0, 1))   # [CC] 0＝全螢幕、1＝退到最遠
        wc = rig['wallmat'].node_tree.nodes['Principled BSDF'].inputs['Base Color']
        wc.default_value = (0.018 * back, 0.017 * back, 0.02 * back, 1)
        wc.keyframe_insert('default_value', frame=f)
        for fo in rig['frames']:                                 # 框從牆裡升出來（藏在牆後 → 正常位置）
            fo.location.z = -0.08 * (1 - back)
            fo.keyframe_insert('location', index=2, frame=f)
    # 全部改線性插值（每格都有 key，不要貝茲過衝）
    for idb in (piv, shp, rig['head'], rig['smat'].node_tree, rig['cam'], rig['wallmat'].node_tree, *rig['frames']):   # [CC]
        ad = getattr(idb, 'animation_data', None)
        if ad and ad.action:
            for fc in getattr(ad.action, 'fcurves', []):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'


def set_mask_mode(rig):
    """遮罩片段：看得到的頭＝白，其他＝黑（畫框擋住的部分也是黑）。"""
    white = bpy.data.materials.new('mask_white')
    white.use_nodes = True
    nt = white.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = rig['head'].data.materials[0].node_tree.nodes['Image Texture'].image
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (1, 1, 1, 1)
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(tex.outputs['Alpha'], mix.inputs['Fac'])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    if hasattr(white, 'surface_render_method'):
        white.surface_render_method = 'BLENDED'
    black = bpy.data.materials.new('mask_black')
    black.use_nodes = True
    black.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0, 0, 0, 1)
    black.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1
    rig['head'].data.materials[0] = white
    rig['bg'].data.materials[0] = black
    rig['wall'].data.materials[0] = black
    rig['shadow'].hide_render = True
    for ob in bpy.data.objects:
        if ob.name.startswith('frame_'):
            ob.data.materials[0] = black
    for ob in bpy.data.objects:
        if ob.type == 'LIGHT':
            ob.hide_render = True
    bpy.context.scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (0, 0, 0, 1)


def render(scene, out_base, frames):
    os.makedirs(os.path.dirname(out_base), exist_ok=True)
    if frames:
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGB'
        for f in frames:
            scene.frame_set(f)
            scene.render.filepath = f'{out_base}_f{f:03d}.png'
            bpy.ops.render.render(write_still=True)
            print('[popout] 輸出', scene.render.filepath)
    else:
        # [CC] Blender 5.x 的 image_settings 已沒有 'FFMPEG' → 先輸出 PNG 序列，再用 ffmpeg 壓 H.264（yuv420p、CRF 14、30fps）
        import shutil, subprocess, glob
        seq = out_base + '_seq'
        shutil.rmtree(seq, ignore_errors=True); os.makedirs(seq)
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGB'
        scene.render.filepath = os.path.join(seq, 'f_####')
        bpy.ops.render.render(animation=True)
        ff = shutil.which('ffmpeg') or os.environ.get('FFMPEG', 'ffmpeg')
        cmd = [ff, '-y', '-loglevel', 'error', '-framerate', str(FPS), '-start_number', '1', '-i', os.path.join(seq, 'f_%04d.png'),
               '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '14', '-preset', 'slow', '-movflags', '+faststart',
               out_base + '.mp4']
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError('[popout] ffmpeg 失敗：' + r.stderr[-500:])
        n = len(glob.glob(os.path.join(seq, '*.png')))
        print('[popout] 輸出', out_base + '.mp4', f'（{n} 格）')
        shutil.rmtree(seq, ignore_errors=True)


def main():
    a = parse_args()
    if a.paint_frac > 0:                                    # [CC]
        global PAINT_FRAC, CAM_FAR
        PAINT_FRAC = a.paint_frac
        CAM_FAR = CAM_D / PAINT_FRAC
        print(f'[popout] PAINT_FRAC = {PAINT_FRAC}')
    p = load_plan(a.plan, a.name, a.act)
    scene, rig = build_scene(a, p)
    bake(scene, rig, build_motion(p, a.act, a.name, rig['ms']))
    frames = [int(x) for x in a.frames.split(',') if x.strip()]
    base = os.path.join(a.out, f'{a.name}_{a.act}')
    render(scene, base, frames)
    if a.act == 'unstable' and not a.nomask:
        set_mask_mode(rig)
        render(scene, base + '_mask', frames)
    print('[popout] 完成')


if __name__ == '__main__':
    main()
