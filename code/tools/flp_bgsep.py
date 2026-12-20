# -*- coding: utf-8 -*-
"""
flp_bgsep.py — P4 背景分離與無縫合成（v11 審查修正版，覆蓋 current/tools/flp_bgsep.py）
本次修正（對應主管審查 #4 與 Z6 自動降級）：
1. 新增 `_can_use_shiftmap(sm, dm)` 前置安全判斷：
   - OpenCV `xphoto.inpaint(INPAINT_SHIFTMAP)` 在圖片任一邊 < 160 px、孔洞比例過小 (<0.5%) 或過大 (>70%)、
     或影像非 3 通道 contiguous uint8 時容易拋出 `Unknown C++ exception`。
   - 先檢查條件並轉成 contiguous `CV_8UC3` / `CV_8UC1`，不符條件時直接乾淨走 `cv2.INPAINT_TELEA` 並記錄原因（`inpaint_reason`），
     真實尺寸人像照片（如 1024x686）則穩定走 ShiftMap（若環境具 opencv-contrib xphoto）。
2. 完整保留 v10 所有功能：`bg_fill`、`mask_stab`、`detail_restore`（避開眼/嘴原畫裂紋補回）、`head_mask_last`、`clean`、`ms_last`。
3. 支援 Z6 自動降級的 `comp_scale`（0.5–1.0）：當 FPS 過低觸發第 4 階降級時，可降低動態遮罩合成解析度以換取幀率。
"""

import os
import time
import numpy as np
import cv2

MS_DIV = 2  # ROI 內部遮罩運算縮放除數

# ==================== [HAIRNECK1219] 側髮保留／背景板／頸漸層修正 開關（2026-12-19 合併）====================
# 沒有 JSON 檔、或檔內 "enable": 0 → 跟 flp_bgsep.before_hairneck_1219.py 完全一樣（一個像素都不變）。
# JSON 檔：LP_HAIRNECK_JSON（預設 C:/td_envs/flp_tmp/hairneck_1219.json）。這裡的鍵都在「載入照片（prepare）」時才讀：
#   lp_engine 偵測到這些鍵改了會自動重新載入照片；其他用 flp_bgsep 的 toe 要重啟 AI / 重新載入照片才生效。
# 引擎端（歪頭）用的 roll_* 鍵也放同一個檔，由 lp_engine 每秒熱更新。
HN_JSON = os.environ.get("LP_HAIRNECK_JSON", "C:/td_envs/flp_tmp/hairneck_1219.json")
HN_DEFAULT = {
    "enable": 0,            # 總開關：0＝全部關（＝原行為）
    # --- 引擎端（lp_engine，熱更新 1 秒內生效）---
    "roll_max": 25.0,       # 歪頭軟上限（度）：roll_eff = L*tanh(roll/L)；0＝不限
    "roll_pivot": 1.0,      # 1＝歪頭支點改在脖子（下巴不往反方向甩）；0＝關
    "roll_pivot_amt": 1.0,  # 支點補償量 0~1
    # --- 去背端（flp_bgsep，載入照片時生效）---
    "hair_keep": 1,         # 1＝兩側垂髮不挖，保留原畫頭髮
    "hair_face_rx": 0.56,   # 臉橢圓半寬（臉框寬倍數）
    "hair_band_y": 0.20,    # 這條線（臉框高倍數）以上的頭頂照挖
    "hair_band_soft": 0.25, # 保留區上緣漸層長度（臉框高倍數；0.01≈原提案的硬邊）
    "hair_bgkey": 1,        # 1＝側髮帶裡 AI 畫成綠色背景的像素讓給原畫頭髮
    "neck_clamp": 1,        # 1＝頸部漸層夾到 AI 貼回範圍內（接縫水平柔和）
    "bg_plate": "",         # 頭後面頭髮背景板圖檔（同構圖）；空字串或檔案不存在＝照舊自動補洞
}
HN_PREP_KEYS = ("hair_keep", "hair_face_rx", "hair_band_y", "hair_band_soft", "hair_bgkey", "neck_clamp", "bg_plate")


def hn_load(path=None):
    """讀 hairneck JSON → (設定 dict, 檔案 mtime 或 None)。沒檔／讀失敗／enable=0 → enable=0（＝全部原行為）。"""
    path = path or HN_JSON
    d = dict(HN_DEFAULT)
    mt = None
    try:
        if os.path.isfile(path):
            mt = os.path.getmtime(path)
            import json
            with open(path, encoding="utf-8-sig") as f:
                for k, v in json.load(f).items():
                    if k in HN_DEFAULT:
                        d[k] = str(v) if isinstance(HN_DEFAULT[k], str) else type(HN_DEFAULT[k])(float(v))
    except Exception as e:
        print("[bgsep] hairneck 設定讀取失敗 → 全部關：%s" % e, flush=True)
        d = dict(HN_DEFAULT)
    if not d["enable"]:
        d = dict(HN_DEFAULT)
    return d, mt


def hn_prep_sig(cfg):
    """去背端（載入照片時）會用到的設定指紋；背景板檔案出現/更新也算改變。"""
    if not cfg["enable"]:
        return "off"
    p = cfg["bg_plate"]
    pm = os.path.getmtime(p) if p and os.path.isfile(p) else None
    return repr(tuple(cfg[k] for k in HN_PREP_KEYS) + (pm,))
# ==================== [HAIRNECK1219] end ====================


def _find_mask_ori_dict(src_info, h, w):
    if not src_info:
        return None
    for k in ("mask_ori_lst", "mask_ori"):
        v = src_info.get(k)
        if isinstance(v, list) and v:
            v = v[0]
        if isinstance(v, np.ndarray) and v.shape[:2] == (h, w):
            m = v[..., 0] if v.ndim == 3 else v
            return (m.astype(np.float32) / (255.0 if m.max() > 1.5 else 1.0))
    return None


def _find_mask_ori(src_info, h, w):
    # [Claude 12-01] real FLP src_info is a list; v11 dict-only version broke BgSep -> keep dict path for fake FLP, then old logic
    if isinstance(src_info, dict):
        return _find_mask_ori_dict(src_info, h, w)
    """FLP src_info: mask_ori is src_info[0][-2] (HxWx3 float, torch or numpy). Fallback: search."""
    cands = []
    try:
        cands.append(src_info[0][-2])
    except Exception:
        pass
    stack = [src_info]
    while stack:
        x = stack.pop()
        if isinstance(x, (list, tuple)):
            stack.extend(x)
        elif isinstance(x, dict):
            stack.extend(x.values())
        else:
            cands.append(x)
    for x in cands:
        if x is None:
            continue
        if hasattr(x, 'detach'):
            x = x.detach().float().cpu().numpy()
        if isinstance(x, np.ndarray) and x.ndim in (2, 3) and x.shape[0] == h and x.shape[1] == w:
            m = x if x.ndim == 2 else x[..., 0]
            return np.clip(m.astype(np.float32), 0, 1)
    return None


def _can_use_shiftmap(sm, dm):
    """
    檢查是否滿足 OpenCV xphoto INPAINT_SHIFTMAP 的穩定執行條件。
    回傳 (ok: bool, reason: str)。
    """
    if not hasattr(cv2, "xphoto") or not hasattr(cv2.xphoto, "inpaint"):
        return False, "opencv-contrib xphoto not installed"
    if sm is None or dm is None or sm.ndim != 3 or sm.shape[2] != 3:
        return False, "input image must be 3-channel RGB/BGR"
    h, w = sm.shape[:2]
    if min(h, w) < 160:
        return False, f"image too small for shiftmap ({w}x{h} < 160)"
    hole_ratio = float(np.mean(dm > 0))
    if hole_ratio < 0.005:
        return False, f"hole too small ({hole_ratio:.4f})"
    if hole_ratio > 0.70:
        return False, f"hole too large ({hole_ratio:.2f})"
    return True, "ok"


class BgSep:
    def __init__(self, params):
        self.params = params
        self._seg = None
        self._prev = None
        self.ready = False
        self.src = None
        self.clean = None
        self.clean_u8 = None
        self.head_static = None
        self.head_mask_last = None
        self.ms_last = 0.0
        self.inpaint_name = "telea"
        self.inpaint_reason = "init"
        self.seg_name = "none"
        self.method = str(params.get("bgsep_method", "seg"))
        self.neck_y = 0
        self.neck_bottom = 0
        self.roi = (0, 0, 0, 0)
        self.hair_keep = None     # [HAIRNECK1219]
        self.hair_s = None
        self.hn = dict(HN_DEFAULT)
        self.hn_sig = "off"

    def _face_box_mediapipe(self, img_rgb):
        try:
            import mediapipe as mp
            with mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.4) as fd:
                res = fd.process(img_rgb)
            if not res.detections:
                return None
            h, w = img_rgb.shape[:2]
            bb = res.detections[0].location_data.relative_bounding_box
            x0 = max(0, int(bb.xmin * w))
            y0 = max(0, int(bb.ymin * h))
            x1 = min(w, int((bb.xmin + bb.width) * w))
            y1 = min(h, int((bb.ymin + bb.height) * h))
            return (x0, y0, x1, y1)
        except Exception:
            return None

    def _person_mask_static(self, img_rgb, face_box):
        h, w = img_rgb.shape[:2]
        try:
            import mediapipe as mp
            if self._seg is None:
                self._seg = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
            m = self._seg.process(img_rgb).segmentation_mask
            if m is not None:
                self.seg_name = "mediapipe"
                return np.clip(m.astype(np.float32), 0.0, 1.0)
        except Exception:
            pass
        # 備援：以臉框橢圓推估頭部遮罩（純 CPU、無 MediaPipe 時亦穩定可用）
        self.seg_name = "ellipse_fallback"
        fx0, fy0, fx1, fy1 = face_box
        cx = int((fx0 + fx1) * 0.5)
        cy = int((fy0 + fy1) * 0.48)
        rx = max(12, int((fx1 - fx0) * 0.78))
        ry = max(16, int((fy1 - fy0) * 0.92))
        m = np.zeros((h, w), np.float32)
        cv2.ellipse(m, (cx, cy), (rx, ry), 0, 0, 360, 1.0, -1)
        return m

    def prepare(self, src_img_rgb, src_info):
        t0 = time.time()
        img = np.ascontiguousarray(src_img_rgb[..., :3]).astype(np.uint8)
        h, w = img.shape[:2]
        self.src = img
        self._prev = None
        self.method = str(self.params.get("bgsep_method", "seg"))
        mo = _find_mask_ori(src_info, h, w)
        hn, _ = hn_load()                     # [HAIRNECK1219] 每次載入照片讀一次（沒檔＝全部關）
        self.hn, self.hn_sig = hn, hn_prep_sig(hn)
        hn_on = bool(hn["enable"])

        face_box = self._face_box_mediapipe(img)
        if face_box is None:
            if mo is not None and mo.max() > 0.5:
                ys, xs = np.where(mo > 0.5)
                cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
                fw = (xs.max() - xs.min()) / 2.3
                fh = (ys.max() - ys.min()) / 2.3
                face_box = (int(cx - fw / 2), int(cy - fh * 0.58), int(cx + fw / 2), int(cy + fh * 0.42))
            else:
                face_box = (int(w * 0.28), int(h * 0.14), int(w * 0.72), int(h * 0.52))

        fx0, fy0, fx1, fy1 = face_box
        self.face_box = face_box   # [HAIRNECK1219] lp_engine 歪頭支點要用（只是記下來，不影響任何輸出）
        fw, fh = max(16, fx1 - fx0), max(16, fy1 - fy0)
        # 12/19 脖子接縫修正（作者：「像把頭砍下來轉」）：
        #   舊版 AI 頭 → 原畫身體 的過渡只有 0.18×臉高（約 16 px）＝一條硬線，轉頭時露出來。
        #   新版：從下巴下方 neck_top_k 慢慢過渡到鎖骨 neck_bot_k（smoothstep），頭轉時脖子是「慢慢扭過去」。
        #   可用環境變數 LP_NECK_TOP / LP_NECK_BOT 調（單位＝臉框高），舊值 0.35 / 0.53。
        neck_top_k = float(os.environ.get("LP_NECK_TOP", self.params.get("neck_top_k", 0.15)))
        neck_bot_k = float(os.environ.get("LP_NECK_BOT", self.params.get("neck_bot_k", 1.10)))
        neck_bot_k = max(neck_bot_k, neck_top_k + 0.1)
        self.neck_y = min(h - 1, int(fy1 + neck_top_k * fh))
        self.neck_bottom = min(h, int(fy1 + neck_bot_k * fh))

        person = self._person_mask_static(img, face_box)
        yy, xx = np.mgrid[0:h, 0:w]
        t = np.clip((self.neck_bottom - yy) / max(1.0, float(self.neck_bottom - self.neck_y)), 0.0, 1.0)
        vfade = (t * t * (3.0 - 2.0 * t)).astype(np.float32)   # smoothstep：頭尾都平滑，沒有折線
        h_cx = 0.5 * (fx0 + fx1)
        h_rad = max(fw * 1.15, 24.0)
        hfade = np.clip(1.0 - (np.abs(xx - h_cx) - h_rad * 0.65) / max(1.0, h_rad * 0.55), 0.0, 1.0).astype(np.float32)
        self.vfade = vfade
        self.hfade = hfade
        head = person * vfade * hfade
        self.head_static = cv2.GaussianBlur(head, (0, 0), 2)
        self.body_w = 1.0 - self.vfade

        # [HAIRNECK1219 (A)] 兩側垂下的頭髮「不挖」，留在 clean_bg 當後層頭髮。
        #   舊版把整顆頭（含兩側長髮）挖掉補成風景；大轉頭時 AI 把側髮轉到臉後面/壓扁 → 那塊只剩補出來的風景＝頭髮被切掉。
        #   新版：臉的橢圓 + 頭頂照挖（AI 會畫）；臉橢圓外、眉毛以下、原本是人的地方（＝側髮）保留原畫。
        self.hair_keep = None
        if hn_on and hn["hair_keep"]:
            e_rx = float(hn["hair_face_rx"]) * fw     # 臉橢圓半寬（臉框寬倍數）
            e_ry = 0.62 * fh
            e_cy = fy0 + 0.45 * fh
            band_y0 = fy0 + float(hn["hair_band_y"]) * fh   # 這條線以上（頭頂）照挖
            outside_face = ((xx - h_cx) / max(1.0, e_rx)) ** 2 + ((yy - e_cy) / max(1.0, e_ry)) ** 2 > 1.0
            side = np.abs(xx - h_cx) >= 0.45 * fw          # 不含脖子那一條
            hk = ((person > 0.5) & outside_face & side & (yy >= band_y0) & (yy < self.neck_bottom)).astype(np.uint8)
            hk = cv2.erode(hk, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))   # 邊緣留 2px 給 AI 蓋
            self.hair_keep = hk
            # [HAIRNECK1219 合併時加] 保留區的上緣改成漸層（hair_band_soft×臉高）＋邊緣羽化：
            #   原提案是硬邊，歪頭時頭移開會露出一塊「上緣一條水平切線」的舊頭髮方塊。
            soft = max(1.0, float(hn["hair_band_soft"]) * fh)
            ramp = np.clip((yy - band_y0) / soft, 0.0, 1.0).astype(np.float32)
            self.hair_keep_w = np.clip(cv2.GaussianBlur(hk.astype(np.float32), (0, 0), 4) * ramp, 0.0, 1.0)

        # 乾淨背景：挖出頭部（稍微膨脹）並補洞，頸部以下永遠保留原圖
        r = max(3, int(0.15 * fh) + 6)
        dig = cv2.dilate((head > 0.2).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        # 12/19：乾淨背景只挖到下巴附近，而且用漸層收掉（舊版在 neck_y 一刀切 → 背景圖上有一條水平線）
        dig_cut = min(h, int(fy1 + 0.05 * fh))
        dig[dig_cut:] = 0
        dig_full = dig   # [HAIRNECK1219] 補洞照舊用整顆頭的洞（關閉時 dig_full 就是 dig，完全不變）
        if self.hair_keep is not None:   # [HAIRNECK1219 (A)] fill 區（強制用 AI）不含側髮
            dig = dig.copy()
            dig[self.hair_keep > 0] = 0
        small = 2 if max(h, w) > 600 else 1
        sm = np.ascontiguousarray(cv2.resize(img, (max(16, w // small), max(16, h // small)), interpolation=cv2.INTER_AREA))
        dm = np.ascontiguousarray(cv2.resize(dig_full * 255, (sm.shape[1], sm.shape[0]), interpolation=cv2.INTER_NEAREST))

        self.inpaint_name = "telea"
        ok_sm, reason_sm = _can_use_shiftmap(sm, dm)
        self.inpaint_reason = reason_sm
        if ok_sm:
            try:
                valid_mask = np.ascontiguousarray((dm == 0).astype(np.uint8) * 255)
                cps = np.zeros_like(sm)
                cv2.xphoto.inpaint(sm, valid_mask, cps, cv2.xphoto.INPAINT_SHIFTMAP)
                self.inpaint_name = "shiftmap"
                self.inpaint_reason = "ok"
            except Exception as e:
                self.inpaint_reason = f"shiftmap_fallback:{type(e).__name__}"
                cps = cv2.inpaint(sm, dm, 9, cv2.INPAINT_TELEA)
        else:
            cps = cv2.inpaint(sm, dm, 9, cv2.INPAINT_TELEA)

        cp = cv2.resize(cps, (w, h), interpolation=cv2.INTER_LINEAR)
        # [HAIRNECK1219 (A) 根治選項] 有「頭後面頭髮背景板」就用它取代自動補洞（和原畫同構圖，縮放成原畫大小；讀不到就照舊）
        plate_p = hn["bg_plate"] if hn_on else ""
        if plate_p and os.path.isfile(plate_p):
            try:
                pl = cv2.imdecode(np.fromfile(plate_p, np.uint8), cv2.IMREAD_COLOR)
                if pl is not None:
                    cp = cv2.resize(cv2.cvtColor(pl, cv2.COLOR_BGR2RGB), (w, h), interpolation=cv2.INTER_AREA)
                    self.inpaint_name = "plate"
            except Exception as e:
                self.inpaint_reason = f"plate_fail:{type(e).__name__}"
        dv0, dv1 = fy1 - 0.20 * fh, fy1 + 0.05 * fh   # 下巴上方 0.2 臉高 → 下巴：挖洞權重 1 → 0
        dvw = np.clip((dv1 - yy) / max(1.0, dv1 - dv0), 0.0, 1.0).astype(np.float32)
        digs = (cv2.GaussianBlur(dig_full.astype(np.float32), (0, 0), 2) * dvw)[..., None]
        if self.hair_keep is not None:   # [HAIRNECK1219 (A)] 側髮區（漸層權重）保留原畫
            digs = digs * (1.0 - self.hair_keep_w)[..., None]
        self.clean_u8 = np.clip(cp * digs + img * (1.0 - digs), 0, 255).astype(np.uint8)
        self.clean = self.clean_u8.astype(np.float32)
        self.dig = dig

        # ROI = FLP 可能變動區域（頸部底以上）
        if mo is not None and mo.max() > 0.01:
            ys, xs = np.where(mo > 0.01)
            rx0, ry0, rx1, ry1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
        else:
            rx0, ry0, rx1, ry1 = 0, 0, w, h
        # [HAIRNECK1219 (B)] neck_bottom（fy1+1.10fh）遠低於 FLP 貼回遮罩 mo 的底邊 → smoothstep 大多落在 AI 沒畫的地方，
        #   實際接縫＝mo 的斜直線底邊。改成：漸層底端夾到 mo 還 ≥0.5 的最低那一列（臉框寬範圍內）。
        if hn_on and hn["neck_clamp"] and mo is not None:
            cx0, cx1 = max(0, fx0), min(w, fx1)
            rows = np.where(mo[:, cx0:cx1].mean(axis=1) >= 0.5)[0]
            if len(rows):
                mo_bot = int(rows.max())
                nb = max(self.neck_y + int(0.12 * fh), mo_bot)
                if nb < self.neck_bottom:
                    self.neck_bottom = nb
                    t = np.clip((self.neck_bottom - yy) / max(1.0, float(self.neck_bottom - self.neck_y)), 0.0, 1.0)
                    self.vfade = (t * t * (3.0 - 2.0 * t)).astype(np.float32)
                    self.body_w = 1.0 - self.vfade
        ry1 = min(ry1, self.neck_bottom)
        rx1 = max(rx0 + MS_DIV, rx0 + (rx1 - rx0) // MS_DIV * MS_DIV)
        ry1 = max(ry0 + MS_DIV, ry0 + (ry1 - ry0) // MS_DIV * MS_DIV)
        self.roi = (rx0, ry0, rx1, ry1)
        sw = max(4, (rx1 - rx0) // MS_DIV)
        sh = max(4, (ry1 - ry0) // MS_DIV)
        self.small_size = (sw, sh)

        def cut(arr):
            sub = arr[ry0:ry1, rx0:rx1]
            return cv2.resize(sub, (sw, sh), interpolation=cv2.INTER_AREA)

        self.vfade_s = cut(self.vfade)
        self.hfade_s = cut(self.hfade)
        self.head_s = cut(self.head_static)
        self.src_s = cut(img).astype(np.int16)
        self.mo_s = cut(mo) if mo is not None else np.ones((sh, sw), np.float32)

        e = max(3, r // 3) | 1
        fz = cv2.erode(dig.astype(np.float32), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (e, e)))
        fz = cv2.GaussianBlur(fz, (0, 0), max(2.0, r / 5.0))
        self.fill_s = cut(np.clip(fz, 0, 1))
        # [HAIRNECK1219 (A)] 側髮帶（縮小版）：hair_key() 用它把「AI 在側髮帶畫成背景」的像素讓給原畫頭髮
        self.hair_s = (cut(self.hair_keep_w)
                       if (self.hair_keep is not None and hn["hair_bgkey"]) else None)

        # 預先快取原畫油畫裂紋高頻細節（避開眼/嘴防鬼影，detail_restore 預設 0）
        cv2.setNumThreads(2)
        src_roi_f = np.ascontiguousarray(img[ry0:ry1, rx0:rx1]).astype(np.float32)
        self._src_detail_roi = src_roi_f - cv2.GaussianBlur(src_roi_f, (0, 0), 2.0)
        dm_r = np.ones((ry1 - ry0, rx1 - rx0), np.float32)
        dm_r[max(0, fy0 + int(0.22 * fh) - ry0):min(ry1 - ry0, fy0 + int(0.55 * fh) - ry0),
             max(0, fx0 + int(0.1 * fw) - rx0):min(rx1 - rx0, fx1 - int(0.1 * fw) - rx0)] = 0.0
        dm_r[max(0, fy0 + int(0.68 * fh) - ry0):min(ry1 - ry0, fy0 + int(0.95 * fh) - ry0),
             max(0, fx0 + int(0.2 * fw) - rx0):min(rx1 - rx0, fx1 - int(0.2 * fw) - rx0)] = 0.0
        self._detail_mask_roi = cv2.GaussianBlur(dm_r, (0, 0), 4.0)[..., None]
        # S11 加速：預先合成帶遮罩的 int16 細節增量圖，每幀免做 3 次 float32 陣列配置，大幅減少 GIL 佔用
        self._detail_delta_i16 = np.ascontiguousarray(np.round(0.35 * self._src_detail_roi * self._detail_mask_roi).astype(np.int16))
        self._frame_idx = 0
        self._cached_seg_m = None
        self._prev_roi_s = None
        self.ready = True
        print(
            "[bgsep] prepare %.0f ms, face_box %s, neck_y %d bottom %d, roi %s, seg %s, inpaint %s (%s), method %s"
            % ((time.time() - t0) * 1000, face_box, self.neck_y, self.neck_bottom, self.roi,
               self.seg_name, self.inpaint_name, self.inpaint_reason, self.method),
            flush=True,
        )
        if hn_on:   # [HAIRNECK1219] 只在開啟時多印一行（關閉時 log 跟原本一樣）
            print("[bgsep] hairneck ON: hair_keep %s, neck_clamp %s, bg_plate %s"
                  % ("off" if self.hair_keep is None else "%d px" % int(self.hair_keep.sum()),
                     hn["neck_clamp"], self.inpaint_name == "plate"), flush=True)

    def hair_key(self, m, roi_rgb):
        """[HAIRNECK1219 (A)] 側髮帶裡，AI 像素如果是「背景色」（G 比 R 高＝綠色風景），就把 alpha 拿掉，
        露出 clean_bg 裡保留的原畫頭髮；AI 的頭髮（R≥G、暗）和皮膚（R≫G）不受影響。關閉時（hair_s=None）原樣回傳 m。"""
        hs = self.hair_s
        if hs is None:
            return m
        cur = cv2.resize(roi_rgb, self.small_size, interpolation=cv2.INTER_AREA).astype(np.float32)
        bgl = np.clip((cur[..., 1] - cur[..., 0] + 2.0) / 10.0, 0.0, 1.0)   # G-R ≤ -2 → 0（頭髮/皮膚），≥ 8 → 1（背景）
        return m * (1.0 - hs * bgl)

    def _seg_frame(self, roi_rgb):
        try:
            if self._seg is None:
                import mediapipe as mp
                self._seg = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
            m = self._seg.process(roi_rgb).segmentation_mask
            return cv2.resize(m.astype(np.float32), self.small_size, interpolation=cv2.INTER_LINEAR)
        except Exception:
            return self.head_s.copy()

    def compose(self, out_org_rgb, out_crop_rgb, src_info):
        t0 = time.perf_counter()
        if not self.ready or float(self.params.get("bgsep", 1.0)) < 0.5:
            self.ms_last = (time.perf_counter() - t0) * 1000
            return out_org_rgb

        rx0, ry0, rx1, ry1 = self.roi
        o_roi = np.ascontiguousarray(out_org_rgb[ry0:ry1, rx0:rx1, :3])
        method = str(self.params.get("bgsep_method", self.method))
        comp_scale = float(np.clip(float(self.params.get("comp_scale", 1.0)), 0.5, 1.0))

        if method == "static":
            m = self.head_s.copy()
        elif method == "diff":
            cur_s = cv2.resize(o_roi, self.small_size, interpolation=cv2.INTER_AREA).astype(np.int16)
            ch = (np.abs(cur_s - self.src_s).mean(axis=2) > 12.0).astype(np.float32)
            ch = cv2.morphologyEx(ch, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            m = np.maximum(self.head_s, ch * self.hfade_s)
        else:
            seg_in = o_roi
            if comp_scale < 0.99:
                sw_in = max(32, int(o_roi.shape[1] * comp_scale))
                sh_in = max(32, int(o_roi.shape[0] * comp_scale))
                seg_in = cv2.resize(o_roi, (sw_in, sh_in), interpolation=cv2.INTER_AREA)
            m = self.hair_key(self._seg_frame(seg_in) * self.hfade_s, o_roi)   # [HAIRNECK1219] 關閉時＝原樣

        # 遮罩時間穩定（mask_stab > 0 時依畫面變動自適應平滑）
        if float(self.params.get("mask_stab", 0.0)) > 0.5:
            cur_s = cv2.resize(o_roi, self.small_size, interpolation=cv2.INTER_AREA).astype(np.float32)
            if self._prev is not None and self._prev_roi_s is not None:
                motion = float(np.abs(cur_s - self._prev_roi_s).mean())
                alpha = 0.25 if motion < 3.0 else (0.55 if motion < 8.0 else 0.85)
                m = alpha * m + (1.0 - alpha) * self._prev
            self._prev = m.copy()
            self._prev_roi_s = cur_s

        bf = float(self.params.get("bg_fill", 1.0))
        if bf > 0:
            m = m + (1.0 - m) * (self.fill_s * bf)
        m = m * self.vfade_s * self.mo_s

        f = float(self.params.get("feather", 12.0))
        if f > 0:
            m = cv2.GaussianBlur(m, (0, 0), max(0.5, f / 2.0 / MS_DIV))
        m = cv2.resize(m, (rx1 - rx0, ry1 - ry0), interpolation=cv2.INTER_LINEAR)
        np.clip(m, 0.0, 1.0, out=m)

        res = self.clean_u8.copy()
        det_amt = float(self.params.get("detail_restore", 0.0))
        if det_amt > 1e-3 and hasattr(self, "_detail_delta_i16"):
            # S11 快速定點合成：純 C++ OpenCV addWeighted 避開 Python float32 分配與 GIL 競爭
            if abs(det_amt - 1.0) < 0.05:
                o_roi = cv2.add(o_roi.astype(np.int16), self._detail_delta_i16).clip(0, 255).astype(np.uint8)
            else:
                o_roi = cv2.addWeighted(o_roi, 1.0, np.clip(128 + self._detail_delta_i16, 0, 255).astype(np.uint8), det_amt, -128.0 * det_amt)

        res[ry0:ry1, rx0:rx1] = cv2.blendLinear(
            o_roi, np.ascontiguousarray(self.clean_u8[ry0:ry1, rx0:rx1]), m, 1.0 - m
        )
        full = np.zeros(self.src.shape[:2], np.float32)
        full[ry0:ry1, rx0:rx1] = m
        self.head_mask_last = full
        self.ms_last = (time.perf_counter() - t0) * 1000
        return res
