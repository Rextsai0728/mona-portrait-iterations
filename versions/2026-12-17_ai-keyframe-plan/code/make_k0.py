# 步驟① K0 / K_empty 底圖（_TASK_v12 3.2）
# 1920x1080：深灰牆(36,34,40)+左上淡打光；深木框(框寬≈畫高5%)+立體陰影；畫高670、水平置中、下緣y=960
import json, os, sys
import numpy as np
from PIL import Image, ImageFilter

V11 = 'C:/td_envs/flp_tmp/v11/'
OUT = 'C:/td_envs/flp_tmp/v12_ai/keyframes/'
os.makedirs(OUT, exist_ok=True)
W, H = 1920, 1080
PH = 670
BOTTOM = 960


def wall():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((x / W) ** 2 + (y / H) ** 2) / np.sqrt(2)      # 0 左上 → 1 右下
    g = 1.0 + 0.10 * (1.0 - d) ** 2                              # 左上亮 10%
    base = np.array([36, 34, 40], np.float32)
    return base[None, None, :] * g[:, :, None]


def build(paint_path):
    p = Image.open(paint_path).convert('RGB')
    pw = int(round(PH * p.width / p.height))
    p = p.resize((pw, PH), Image.LANCZOS)
    x0 = (W - pw) // 2
    y0 = BOTTOM - PH
    fw = int(round(PH * 0.05))
    img = wall()
    # 框投在牆上的陰影（往右下偏移、模糊）
    sh = Image.new('L', (W, H), 0)
    sh.paste(255, (x0 - fw + 10, y0 - fw + 14, x0 + pw + fw + 10, y0 + PH + fw + 14))
    sh = np.asarray(sh.filter(ImageFilter.GaussianBlur(14)), np.float32) / 255.0
    img *= (1.0 - 0.55 * sh)[:, :, None]
    # 木框：深木色＋外亮內暗的斜面
    wood = np.array([74, 46, 26], np.float32)
    for i in range(fw):
        t = i / max(1, fw - 1)                      # 0 外緣 → 1 內緣
        shade = 1.15 - 0.45 * t
        c = wood * shade
        img[y0 - fw + i, x0 - fw + i:x0 + pw + fw - i] = c * 1.08   # 上（受光）
        img[y0 + PH + fw - 1 - i, x0 - fw + i:x0 + pw + fw - i] = c * 0.80  # 下
        img[y0 - fw + i:y0 + PH + fw - i, x0 - fw + i] = c * 1.02    # 左
        img[y0 - fw + i:y0 + PH + fw - i, x0 + pw + fw - 1 - i] = c * 0.85  # 右
    img = np.clip(img, 0, 255).astype(np.uint8)
    img[y0:y0 + PH, x0:x0 + pw] = np.asarray(p)
    return img, dict(x=x0, y=y0, w=pw, h=PH, frame_w=fw, canvas=[W, H])


k0, rect = build(V11 + 'mona_cc0.jpg')
ke, rect2 = build(V11 + 'mona_empty.png')
Image.fromarray(k0).save(OUT + 'K0.png')
Image.fromarray(ke).save(OUT + 'K_empty.png')
rect['note'] = '畫作（不含框）在 1920x1080 的位置；TD LIVE 把 LivePortrait 輸出貼回這裡'
json.dump(rect, open(OUT + 'K0_paint_rect.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

m = np.ones((H, W), bool)
m[rect['y']:rect['y'] + rect['h'], rect['x']:rect['x'] + rect['w']] = False
diff = int(np.abs(k0.astype(int) - ke.astype(int))[m].max())
print(('PASS' if diff == 0 else 'FAIL') + ': K0 與 K_empty 畫框外最大差 = %d' % diff)
print('rect', rect)
