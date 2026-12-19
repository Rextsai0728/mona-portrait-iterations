# 步驟② 關鍵格檢查（_TASK_v12 3.3）
# 用法：python check_keyframes.py K1.png [K2.png ...]   （檔名開頭 K_empty 的會用空畫規則）
# 跑在 C:/FasterLivePortrait/venv（有 mediapipe）
import json, os, sys
import numpy as np
import cv2
import mediapipe as mp

KF = 'C:/td_envs/flp_tmp/v12_ai/keyframes/'
W, H = 1920, 1080


def imread(p):
    a = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
    if a is None:
        raise SystemExit('讀不到 ' + p)
    return a


def imwrite(p, a):
    cv2.imencode('.jpg', a, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(p)


R = json.load(open(KF + 'K0_paint_rect.json', encoding='utf-8'))
x0, y0, pw, ph, fw = R['x'], R['y'], R['w'], R['h'], R['frame_w']
K0 = imread(KF + 'K0.png')
fd = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.4)


def face_w(img):
    r = fd.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    if not r.detections:
        return 0.0, None
    d = max(r.detections, key=lambda d: d.location_data.relative_bounding_box.width)
    b = d.location_data.relative_bounding_box
    return b.width * W, (int(b.xmin * W), int(b.ymin * H), int(b.width * W), int(b.height * H))


K0_FW, _ = face_w(K0)
outside = np.ones((H, W), bool)
outside[y0:y0 + ph, x0:x0 + pw] = False


def check(path):
    name = os.path.splitext(os.path.basename(path))[0]
    img = imread(path)
    h, w = img.shape[:2]
    lines = ['== %s (%dx%d)' % (name, w, h)]
    ok = True
    if abs(w / h - W / H) > 0.02:
        lines.append('FAIL: 比例不是 16:9（AI 改了畫面比例）→ 請重生或裁成 16:9')
        ok = False
    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
    diff = np.abs(img.astype(np.int16) - K0.astype(np.int16)).mean(2)
    # 框外差很大的像素＝人物探出（允許）；其餘的牆＋框要和 K0 一樣
    person = ((diff > 35) & outside).astype(np.uint8)
    person = cv2.morphologyEx(person, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    near = cv2.dilate(person, np.ones((31, 31), np.uint8)).astype(bool)
    keep = outside & ~near
    rmse = float(np.sqrt(((img.astype(np.float32) - K0.astype(np.float32)) ** 2)[keep].mean()))
    t = rmse < 6.0
    ok &= t
    lines.append('%s: 框外牆＋框 RMSE = %.2f / 255（< 6；人物探出處已排除）' % ('PASS' if t else 'FAIL', rmse))
    fr = np.zeros((H, W), bool)
    fr[y0 - fw:y0 + ph + fw, x0 - fw:x0 + pw + fw] = True
    fr &= outside & ~near
    frm = float(np.sqrt(((img.astype(np.float32) - K0.astype(np.float32)) ** 2)[fr].mean())) if fr.any() else 0.0
    t = frm < 10.0
    ok &= t
    lines.append('%s: 畫框位置 RMSE = %.2f / 255（< 10；畫框被移動或縮放會變大）' % ('PASS' if t else 'FAIL', frm))
    frac = person.mean() * 100
    import re
    m = re.search(r'K(_EMPTY|\d)', name.upper())
    tag = m.group(0) if m else ''
    is_empty = tag == 'K_EMPTY'
    is_inside = tag in ('K5', 'K6', 'K7', 'K8')
    if person.any():
        ys, xs = np.nonzero(person)
        lines.append('INFO: 框外人物像素 %.2f%%，外接框 x %d–%d、y %d–%d（畫框外緣 x %d–%d、y %d–%d）'
                     % (frac, xs.min(), xs.max(), ys.min(), ys.max(), x0 - fw, x0 + pw + fw, y0 - fw, y0 + ph + fw))
    if is_empty or is_inside:
        t = frac < 0.3
        ok &= t
        lines.append('%s: 人物留在畫裡（框外人物像素 %.2f%% < 0.3%%）' % ('PASS' if t else 'FAIL', frac))
    elif tag in ('K1', 'K2', 'K3', 'K4'):
        out_top = person.any() and (ys.min() < y0 - fw or xs.min() < x0 - fw)
        lines.append('%s: 人物上緣高於畫框上緣或超出左緣' % ('PASS' if out_top else 'FAIL'))
        ok &= bool(out_top)
        band = person[y0 + ph:y0 + ph + fw, x0 - fw:x0 + pw + fw]
        hand = band.mean() * 100
        lines.append('%s: 手蓋到下框（下框被遮 %.1f%% ≥ 3%%）' % ('PASS' if hand >= 3 else 'FAIL', hand))
        ok &= hand >= 3
    fwid, box = face_w(img)
    if is_empty:
        t = fwid == 0
        lines.append('%s: 空畫裡偵測不到臉' % ('PASS' if t else 'FAIL'))
        ok &= t
    else:
        ratio = fwid / K0_FW if K0_FW else 0
        need = 1.6 if tag == 'K1' else 0
        if need:
            t = ratio >= need
            ok &= t
            lines.append('%s: 臉寬 %.0f px ÷ K0 %.0f px = %.2f（≥ 1.6）' % ('PASS' if t else 'FAIL', fwid, K0_FW, ratio))
        else:
            lines.append('INFO: 臉寬 %.0f px（K0 %.0f px，比例 %.2f）%s' % (fwid, K0_FW, ratio, '' if fwid else '← 偵測不到臉（側臉/捧臉時正常）'))
    # 視覺化：紅＝框外人物、黃＝畫作位置
    vis = img.copy()
    vis[person.astype(bool)] = (0.5 * vis[person.astype(bool)] + [0, 0, 127]).astype(np.uint8)
    cv2.rectangle(vis, (x0, y0), (x0 + pw, y0 + ph), (0, 255, 255), 2)
    if box:
        cv2.rectangle(vis, (box[0], box[1]), (box[0] + box[2], box[1] + box[3]), (0, 255, 0), 2)
    imwrite(os.path.join(os.path.dirname(path) or '.', name + '_check.jpg'), cv2.resize(vis, (960, 540)))
    lines.append('總結：%s' % ('PASS 可以用' if ok else 'FAIL 請重生（看上面哪一項）'))
    return '\n'.join(lines)


if __name__ == '__main__':
    out = '\n\n'.join(check(p) for p in sys.argv[1:])
    print(out)
    open(KF + 'check_log.txt', 'a', encoding='utf-8').write(out + '\n\n')
