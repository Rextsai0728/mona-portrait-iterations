# -*- coding: utf-8 -*-
"""
flp_head.py — HeadRunner：取代 FasterLivePortraitPipeline.run()（v7 頭部精修，Claude Code 2026-11-30）
照 FLP run()/_run() 原始碼複製再加 hook，不改 FLP 檔。
  P1 穩定裁切框：重新定位時用當下 landmark 決定一次，之後只用「眼角+鼻子」錨點極慢跟隨（死區內不動）
     → 挑眉時眉毛 landmark 變化不再推動裁切框（原本每格重算 bbox＝挑眉整顆頭往上跑的主因）
  P2 scale 鎖定（scale_follow 0~0.3，先用線上回歸扣掉 pitch 造成的 scale 變化）；角度乘幅度＋超過 ±25° 柔和壓縮
  t 的 x,y 乘 move_amt＋死區（臉高 2%）、z=0；pitch/yaw/roll/t/scale/exp 各自 One Euro（FLP utils.OneEuroFilter）
  P3 expr 不是 None：lip/eye 部位不用駕駛 exp 差值，改 retarget_lip/retarget_eye 指定開合；眉毛 exp(kp1,2)×exp_brow
     組合（FLP _run 在 relative+retarget 時會丟掉全部動作＝只剩 x_s+delta，不能用）→ 自己組：
     x_d = s*(x_c@R + exp) + t  ＋ eye_delta ＋ lip_delta → stitching（一定開）→ warp → paste back
參數全部每格即時讀 params dict。
"""
import math
import numpy as np
import torch
import cv2

from src.utils.crop import parse_bbox_from_landmark, crop_image_by_bbox, paste_back_pytorch
from src.utils.utils import get_rotation_matrix, calc_lip_close_ratio, calc_eye_close_ratio
from src.utils import utils

LIP_IDX = [6, 12, 14, 17, 19, 20]
EYE_IDX = [11, 13, 15, 16, 18]
BROW_IDX = [1, 2]
ANCHOR_IDX = [0, 12, 24, 36] + list(range(185, 203))   # 眼角＋鼻子（不含眉毛、嘴）
BROW_LMK = list(range(145, 185))                        # 203 點眉毛區
# 實測（eval d10 挑眉段）：FLP motion_extractor 把「挑眉」讀成「抬頭」pitch 約 -4~5°，
# 輸出頭就往上跑 4~6% 臉長（關掉 pitch 只剩 1.2%）。用眉毛 landmark 量挑眉量，把這段假 pitch 加回去。
BROW_PITCH_K = 35.0   # 度 / 眉高比例。d10 實測最佳約 70，wcam(戴眼鏡) 約 0 → 因人而異，先取中間；之後應由校正③量（眉高比例 = 眼角中心到眉毛 ÷ 眼嘴距離）


BROW_PITCH_GATE = 0.0
PITCH_SCALE_K = 0.0   # 預設值見 eval 結果（d10/d11 實測後填）


def brow_feat(l):
    """眉毛高度：眼角中心(不受眨眼影響)到眉毛平均 y ÷ 眼角到嘴角中心距離"""
    ec = l[[0, 12, 24, 36]].mean(0)
    em = float(np.linalg.norm((l[48] + l[66]) / 2 - ec)) + 1e-6
    return float(ec[1] - l[BROW_LMK, 1].mean()) / em


# ---- v10 新增：純 numpy 21 點官方感增益表、真實 dt One Euro 與鼻眼幾何比例 ----
EXP_GAINS_OFFICIAL = np.array([
    1.25, 1.35, 1.35, 1.25, 1.25, 1.20, 0.50,
    1.20, 0.30, 0.30, 1.15, 1.15, 0.40, 1.05,
    1.20, 1.15, 1.05, 1.20, 0.50, 1.30, 1.25,
], dtype=np.float64)
EXP_NOISE_FLOOR = np.array([
    0.0007, 0.0004, 0.0005, 0.0004, 0.0007, 0.0008, 0.0002,
    0.0004, 0.0002, 0.0002, 0.0004, 0.0003, 0.0002, 0.0003,
    0.0005, 0.0002, 0.0002, 0.0004, 0.0002, 0.0009, 0.0008,
], dtype=np.float64)
# R7: 依 Y5 實測與 04_euro1 消融教訓校正的每通道 One Euro 建議表
# 重點：pitch/roll/t 的 min_cutoff 壓低（0.85/0.75/0.65）抑制 A1 臉中心微抖；eye/mouth 拉高（4.0/2.2）保眨眼與說話靈敏
EURO_V10_TABLE = {
    "p": (0.85, 0.04), "y": (1.10, 0.06), "r": (0.75, 0.03), "t": (0.65, 0.03), "s": (0.70, 0.02),
    "exp_brow": (1.8, 0.15), "exp_eye": (4.0, 0.50), "exp_mouth": (2.2, 0.25), "exp": (1.6, 0.20),
    "lip": (2.2, 0.25), "eye": (4.0, 0.50),
}

def nose_ratio_of(l):
    eye_c_y = 0.25 * (l[0, 1] + l[12, 1] + l[24, 1] + l[36, 1])
    iod = float(np.hypot(l[36, 0] - l[0, 0], l[36, 1] - l[0, 1])) + 1e-6
    return float((l[201, 1] - eye_c_y) / iod)

class RealDtOneEuro:
    def __init__(self, min_cutoff=1.0, beta=0.05, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = float(min_cutoff), float(beta), float(d_cutoff)
        self.x_prev = self.dx_prev = None
    def process(self, x, dt=1.0/30.0, min_cutoff=None):
        mc = self.min_cutoff if min_cutoff is None else float(min_cutoff)
        arr = np.asarray(x, dtype=np.float64); sc = (np.ndim(x) == 0)
        if self.x_prev is None:
            self.x_prev, self.dx_prev = arr.copy(), np.zeros_like(arr)
            return float(arr) if sc else arr.copy()
        dt = max(float(dt), 1e-4)
        dx = (arr - self.x_prev) / dt
        ad = 1.0 / (1.0 + (1.0 / (2.0 * math.pi * self.d_cutoff)) / dt)
        dx_hat = ad * dx + (1.0 - ad) * self.dx_prev
        cut = np.maximum(mc + self.beta * np.abs(dx_hat), 1e-4)
        a = 1.0 / (1.0 + (1.0 / (2.0 * math.pi * cut)) / dt)
        x_hat = a * arr + (1.0 - a) * self.x_prev
        self.x_prev, self.dx_prev = x_hat, dx_hat
        return float(x_hat) if sc else x_hat

DEFAULTS = dict(rot_pitch=1.0, rot_yaw=1.0, rot_roll=1.0, move_amt=0.3, scale_follow=0.0,
                exp_brow=1.0, exp_eye=1.0, exp_mouth=1.0, mouth_max=0.55, smooth_rot=1.0, smooth_exp=1.0,
                lip_keep_xz=0.7, lip_keep_y=0.3,
                decouple_mode=0.0, mouth_pitch_k=0.0, euro_preset=0.0, exp_gain_preset=0.0,
                scale_comp=0.0, scale_pitch_k=-0.0025, scale_mouth_k=0.18,
                a1_pivot_comp=0.0, mouth_close_lock=0.0)


def soft_limit(x, knee=25.0, span=15.0):
    """|x|<=knee 原值；超過用 tanh 柔和壓縮，最多 knee+span"""
    a = abs(x)
    if a <= knee:
        return x
    return math.copysign(knee + span * math.tanh((a - knee) / span), x)


def dead(x, dz):
    return np.sign(x) * np.maximum(np.abs(x) - dz, 0.0)


class HeadRunner:
    BASE_CUT = 4.0   # FLP 預設 OneEuroFilter(4, 0.3)
    BETA = 0.3

    def __init__(self, pipe, params):
        self.pipe = pipe
        self.params = params
        self.last_bbox = None
        self.recenter()

    # ---------------------------------------------------------------- utils
    def P(self, k):
        try:
            return float(self.params.get(k, DEFAULTS[k]))
        except Exception:
            return DEFAULTS[k]

    def recenter(self):
        """重設裁切框與基準姿勢（不清校正）"""
        self._need_reset = True
        self.box = None          # [cx, cy, size]
        self.anchor0 = None
        self.base = None
        self.f = {}
        self.k_ps = 0.0          # d log(scale) / d pitch 線上估計
        self._sxx, self._sxy = 1e-6, 0.0
        self.b0 = None
        self._bhist = []

    def _brow_k(self, expr):
        """挑眉→假 pitch 補償係數：params _brow_pitch_k（測試覆寫）> profile brow_pitch_k（校正③量的）> 35"""
        if "_brow_pitch_k" in self.params:
            return float(self.params["_brow_pitch_k"])
        try:
            v = expr.prof.get("brow_pitch_k") if expr is not None else None
            if v is not None:
                return float(v)
        except Exception:
            pass
        return BROW_PITCH_K

    def _filt(self, name, x, smooth, dt=None):
        if int(self.P("euro_preset")) == 1:
            mc, bt = EURO_V10_TABLE.get(name, (1.5, 0.05))
            key = ("v10", name)
            f = self.f.get(key)
            if f is None:
                f = self.f[key] = RealDtOneEuro(mc, bt)
            return f.process(x, dt=(dt or getattr(self, "_dt", 1.0/30.0)), min_cutoff=mc / max(smooth, 0.1))
        f = self.f.get(name)
        if f is None:
            f = self.f[name] = utils.OneEuroFilter(self.BASE_CUT, self.BETA)
        f.mincutoff = self.BASE_CUT / max(smooth, 1e-3)
        return f.process(x)

    # ---------------------------------------------------------------- 裁切框
    def _update_box(self, lmk):
        cp = self.pipe.cfg.crop_params
        anchor = lmk[ANCHOR_IDX].mean(0)
        if self.box is None or self.anchor0 is None:
            bb = parse_bbox_from_landmark(lmk, scale=cp.dri_scale, vx_ratio_crop_video=cp.dri_vx_ratio,
                                          vy_ratio=cp.dri_vy_ratio)
            c = bb["center"]
            self.box = np.array([c[0], c[1], float(bb["size"][0])], np.float64)
            self.anchor0 = anchor.copy()
            self.box_c0 = self.box[:2].copy()
            self.box0 = self.box.copy()
            return
        # 目標中心 = 初始中心 + 錨點位移；死區 6% 框大小內不動，之後慢慢跟（大位移 >20% 快跟）
        tgt = self.box_c0 + (anchor - self.anchor0)
        dev = tgt - self.box[:2]
        d = float(np.linalg.norm(dev))
        size = self.box[2]
        dz = 0.06 * size
        if d > dz:
            alpha = 0.3 if d > 0.2 * size else 0.05
            self.box[:2] += dev / d * (d - dz) * alpha
        # 大小：只在臉明顯變大變小（±20%，用眼角距離＋鼻長）才慢慢跟
        sz = np.linalg.norm(lmk[0] - lmk[36]) + np.linalg.norm(lmk[[185, 196, 199]].mean(0) - lmk[[189, 190, 191]].mean(0))
        if not hasattr(self, "_sz0") or self._need_size0:
            self._sz0, self._need_size0 = sz, False
        r = sz / max(self._sz0, 1e-6)
        if abs(math.log(max(r, 1e-6))) > 0.2:
            self.box[2] += (self.box0[2] * r - self.box[2]) * 0.05

    # ---------------------------------------------------------------- 主函式
    def run(self, frame_bgr, img_src, src_info, first_frame=False, expr=None, realtime=False, dsize=512):
        pipe, ip = self.pipe, self.pipe.cfg.infer_params
        import time as _t
        _now = _t.perf_counter()
        self._dt = float(np.clip(_now - getattr(self, '_prev_run_t', _now - 1.0/30.0), 0.005, 0.25))
        self._prev_run_t = _now
        if first_frame:
            self.recenter()
        img_bgr = frame_bgr
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        I_p_pstbk = torch.from_numpy(img_src).to(pipe.device).float()

        # ---- landmark（照 FLP run）----
        if pipe.src_lmk_pre is None:
            faces = pipe.model_dict["face_analysis"].predict(img_bgr)
            if len(faces) == 0:
                return None, None, None, None
            lmk = pipe.model_dict["landmark"].predict(img_rgb, faces[0])
        else:
            lmk = pipe.model_dict["landmark"].predict(img_rgb, pipe.src_lmk_pre)
        pipe.src_lmk_pre = lmk.copy()

        if self._need_reset:
            self.box = None
            self._need_size0 = True
        self._update_box(lmk)
        cx, cy, s = self.box
        gb = [cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2]
        self.last_bbox = [float(v) for v in gb]
        ret = crop_image_by_bbox(img_rgb, gb, lmk=lmk, dsize=dsize, flag_rot=False, borderValue=(0, 0, 0))
        lmk_crop = ret["lmk_crop"]
        img_crop = cv2.resize(ret["img_crop"], (256, 256))

        input_eye_ratio = calc_eye_close_ratio(lmk_crop[None])
        input_lip_ratio = calc_lip_close_ratio(lmk_crop[None])
        pitch, yaw, roll, t, exp, scale, kp = pipe.model_dict["motion_extractor"].predict(img_crop)
        p, y, r = float(pitch.ravel()[0]), float(yaw.ravel()[0]), float(roll.ravel()[0])
        # ---- P1：挑眉造成的假 pitch 補回 ----
        bf = brow_feat(lmk_crop)
        if self._need_reset or self.b0 is None:
            self._bhist = []
        self._bhist = (self._bhist + [bf])[-45:]          # 約 5 秒
        self.b0 = float(np.percentile(self._bhist, 30))   # 放鬆眉高＝近 5 秒偏低的值（挑眉是短暫往上）
        db = max(bf - self.b0, 0.0)
        p_meas = p
        self.brow_k = self._brow_k(expr)
        _dm = int(self.P('decouple_mode'))
        if _dm == 0:
            p = p + self.brow_k * db
        elif _dm == 1:
            # R2 修正：用歷史中位數（非 p30）當靜止眉高基準，且只在真正挑眉（db_med > 0.015）時才扣，
            # 徹底消除 02_decouple1 原本全程常數平移 -0.28 度的問題
            _b0_med = float(np.median(self._bhist)) if self._bhist else bf
            _db_med = max(bf - _b0_med, 0.0)
            _nr = nose_ratio_of(lmk_crop)
            if self._need_reset or not hasattr(self, '_nr0'): self._nr0 = _nr
            _db_eff = 0.0 if _db_med <= 0.015 else (_db_med - 0.015)
            _ngate = float(np.clip(1.0 - max(0.0, abs(_nr - self._nr0) - 0.05) / 0.12, 0.25, 1.0))
            p = p + self.brow_k * _db_eff * _ngate
        else:
            _nr = nose_ratio_of(lmk_crop)
            if self._need_reset or not hasattr(self, '_nr0'): self._nr0 = _nr
            _ngate = float(np.clip(1.0 - max(0.0, abs(_nr - self._nr0) - 0.05) / 0.12, 0.25, 1.0))
            _e_np = np.asarray(exp, np.float64).reshape(21, 3)
            _er = getattr(self, '_e12_0', (_e_np[1, 1], _e_np[2, 1]))
            if self._need_reset or not hasattr(self, '_e12_0'): self._e12_0 = (_e_np[1, 1], _e_np[2, 1])
            _xv = np.array([db / 0.03, (_e_np[1, 1] - _er[0]) / 0.004, (_e_np[2, 1] - _er[1]) / 0.005])
            p = p - float(np.dot([0.194, -0.318, 0.100], _xv)) * _ngate
        _mpk = self.P('mouth_pitch_k')
        if _mpk > 1e-4:
            _mr_raw = float(input_lip_ratio.ravel()[0]) * 0.25
            p = p - _mpk * max(0.0, _mr_raw - 0.003)
        # 挑眉閘門（brow_pitch_gate 0..1，預設 0）：眉毛在挑時把 pitch 拉向挑眉前的值（線性補償補不乾淨的殘差）
        gate = float(self.params.get("brow_pitch_gate", BROW_PITCH_GATE))
        if db <= 1e-4 or getattr(self, "_p_hold", None) is None or self._need_reset:
            self._p_hold = p
        elif gate > 0:
            w = min(db / 0.03, 1.0) * min(gate, 1.0)
            p = p * (1.0 - w) + self._p_hold * w
        if expr is not None:
            expr.head_meas = dict(brow_feat=bf, pitch=p_meas)   # 給 Expr 校正③量個人 brow_pitch_k

        if self._need_reset or self.base is None:
            self.base = dict(p=p, y=y, r=r, t=t.copy(), exp=exp.copy(), scale=float(scale.ravel()[0]),
                             R=get_rotation_matrix(pitch, yaw, roll))
            self.f = {}
            self._need_reset = False
        b = self.base

        x_s_info, source_lmk, R_s, f_s, x_s, x_c_s, lip_delta_before_animation, flag_lip_zero, mask_ori_float, M = \
            src_info[0]

        # ---- 旋轉：差值 → 幅度 → 柔和壓縮 → One Euro ----
        sr = self.P("smooth_rot")
        dp = self._filt("p", soft_limit((p - b["p"]) * self.P("rot_pitch")), sr)
        dy = self._filt("y", soft_limit((y - b["y"]) * self.P("rot_yaw")), sr)
        dr = self._filt("r", soft_limit((r - b["r"]) * self.P("rot_roll")), sr)
        a = lambda v: np.array([[v]], np.float64)
        R_d = get_rotation_matrix(a(b["p"] + dp), a(b["y"] + dy), a(b["r"] + dr))
        R_new = (R_d @ np.transpose(b["R"], (0, 2, 1))) @ R_s

        # ---- 位移：x,y × move_amt ＋死區（臉高 2%）、z=0 ----
        face_h = 2.0 / max(float(self.pipe.cfg.crop_params.dri_scale), 0.5)   # 裁切框內臉高（kp 單位約）
        dt = (t - b["t"]).astype(np.float64).reshape(-1)
        dt_xy = dead(dt[:2], 0.02 * face_h) * self.P("move_amt")
        dt_xy = self._filt("t", dt_xy, sr)
        t_new = x_s_info["t"].copy().astype(np.float64)
        t_new[..., 0] += dt_xy[0]
        t_new[..., 1] += dt_xy[1]
        # R3 修正（a1_pivot_comp > 0 時啟用，v7 預設 0 不變）：
        # 實測 corr(o_cy, i_pitch) = +0.953，抬頭旋轉繞頸部樞軸會把 2D 臉中心往下/上拉動，
        # 加上反向樞軸平移補償可把 A1 臉中心位移從 ~0.035 壓至 < 0.018
        _a1c = float(self.P("a1_pivot_comp"))
        if _a1c > 1e-4:
            t_new[..., 1] -= _a1c * 0.0028 * float(dp)
        t_new[..., 2] = 0

        # ---- 縮放：鎖定；scale_follow 先扣 pitch 影響 ----
        ls = math.log(max(float(scale.ravel()[0]), 1e-6) / max(b["scale"], 1e-6))
        rawdp = p - b["p"]
        self._sxx = 0.98 * self._sxx + rawdp * rawdp
        self._sxy = 0.98 * self._sxy + rawdp * ls
        if self._sxx > 50:   # 有足夠 pitch 變化才估
            self.k_ps = float(np.clip(self._sxy / self._sxx, -0.015, 0.015))
        ls_c = ls - self.k_ps * rawdp
        sf = min(max(self.P("scale_follow"), 0.0), 0.3)
        ls_c = self._filt("s", ls_c, sr)
        # P2b：仰俯時 warp 出來的臉會變大變小 → 依「實際套用的 pitch」微調 scale（pitch_scale_k：每度比例，−0.0025＝−0.25%/度）
        psk = float(self.params.get("pitch_scale_k", PITCH_SCALE_K))
        _sc_comp_mult = 1.0
        if int(self.P("scale_comp")) >= 1:
            _spk = float(self.P("scale_pitch_k"))
            _smk = float(self.P("scale_mouth_k"))
            _m_est = max(0.0, float(input_lip_ratio.ravel()[0]) * 0.25 - 0.003)
            _sc_comp_mult = float(np.clip(1.0 + _spk * float(dp) + _smk * _m_est, 0.85, 1.15))
        scale_new = x_s_info["scale"] * math.exp(sf * ls_c) * (1.0 + psk * float(dp)) * _sc_comp_mult

        # ---- 表情 ----
        se = self.P("smooth_exp")
        dexp = self._filt("exp", (exp - b["exp"]).astype(np.float64), se)
        gain = np.ones((1, dexp.shape[1], 3))
        gain[:, BROW_IDX] = self.P("exp_brow")
        ed = None
        if expr is None:
            gain[:, LIP_IDX] = self.P("exp_mouth")
            gain[:, EYE_IDX] = self.P("exp_eye")
        else:
            # 嘴：開合交給 retarget_lip，但保留駕駛臉的嘴形（笑、嘟嘴）→ x,z 分量保留 lip_keep_xz、y 分量 lip_keep_y
            km = self.P("exp_mouth")
            gain[:, LIP_IDX, 0] = gain[:, LIP_IDX, 2] = self.P("lip_keep_xz") * km
            gain[:, EYE_IDX] = 0.0
            try:
                ed = expr.update(lmk_crop, source_lmk)
            except Exception as e:
                print("[head] expr.update 失敗：", e)
                ed = None
            _lip_y_scale = 1.0
            if float(self.P("mouth_close_lock")) >= 0.5 and ed is not None:
                # R4 修正：使用者閉嘴（mouth < 0.02）時把垂直嘴唇 exp 殘差門控為 0，徹底消除閉嘴微張漏開
                _lip_y_scale = float(np.clip(ed.get("mouth", 0.0) / 0.12, 0.0, 1.0))
            gain[:, LIP_IDX, 1] = self.P("lip_keep_y") * km * _lip_y_scale

        if int(self.P("exp_gain_preset")) >= 1:
            _g21 = EXP_GAINS_OFFICIAL * (1.25 if int(self.P("exp_gain_preset")) == 2 else 1.0)
            _mag = np.linalg.norm(dexp[0], axis=1, keepdims=True) + 1e-9
            _shr = np.maximum(0.0, _mag - EXP_NOISE_FLOOR[:, None]) / _mag
            dexp = dexp * _shr[None, :, :]
            gain = gain * _g21[None, :, None]
        _d_app = gain * dexp
        if int(self.P("exp_gain_preset")) >= 1:
            _d_app = 0.08 * np.tanh(_d_app / 0.08)
        if getattr(self, "editor", None) is not None:
            _ed_d, _ = self.editor.delta(x_s_info, t_now=_now)
            _d_app = _d_app + _ed_d
        delta_new = x_s_info["exp"] + _d_app

        x_d = scale_new * (x_c_s @ R_new + delta_new) + t_new
        x_d = x_d.astype(np.float32)

        if ed is not None:
            nk = x_s.shape[1]
            k = scale_new / x_s_info["scale"]
            lt = np.asarray(ed.get("lip_ratio_target"), np.float64).reshape(-1)
            et = np.asarray(ed.get("eye_ratio_target"), np.float64).reshape(-1)
            lt = self._filt("lip", lt, se)
            et = self._filt("eye", et, se)
            lip_in = lt.reshape(1, 2) if lt.size == 2 else pipe.calc_combined_lip_ratio([[float(lt.mean())]], source_lmk)
            eye_in = et.reshape(1, 3) if et.size == 3 else pipe.calc_combined_eye_ratio([[float(et.mean())]], source_lmk)
            lip_delta = pipe.retarget_lip(x_s, lip_in.astype(np.float32))
            eye_delta = pipe.retarget_eye(x_s, eye_in.astype(np.float32))
            x_d = x_d + (lip_delta.reshape(-1, nk, 3) + eye_delta.reshape(-1, nk, 3)) * k
            x_d = pipe.stitching(x_s, x_d)          # stitching 一定開
        else:
            x_d = pipe.stitching(x_s, x_d)
            if flag_lip_zero and lip_delta_before_animation is not None:
                x_d = x_d + lip_delta_before_animation.reshape(-1, x_s.shape[1], 3)

        x_d = x_s + (x_d - x_s) * ip.driving_multiplier
        out_crop = pipe.model_dict["warping_spade"].predict(f_s, x_s, x_d.astype(np.float32))
        if not realtime and ip.flag_pasteback and mask_ori_float is not None:
            I_p_pstbk = paste_back_pytorch(out_crop, M, I_p_pstbk, mask_ori_float)
        out_crop = out_crop.to(dtype=torch.uint8).cpu().numpy()
        out_org = I_p_pstbk.to(dtype=torch.uint8).cpu().numpy()

        # ---- info ----
        br = 0.0
        try:
            fl = np.linalg.norm(lmk_crop[[185, 196, 199]].mean(0) - lmk_crop[[126, 127]].mean(0)) + 1e-6
            br = float((lmk_crop[[6, 30]].mean(0)[1] - lmk_crop[145:185].mean(0)[1]) / fl)
        except Exception:
            pass
        info = dict(pitch=float(dp), yaw=float(dy), roll=float(dr), pitch_raw=p, yaw_raw=y, roll_raw=r,
                    t=[float(dt_xy[0]), float(dt_xy[1])], scale=float(scale_new / x_s_info["scale"]),
                    mouth_open=float(ed.get("mouth", 0)) if ed else float(input_lip_ratio.ravel()[0]),
                    eye_open=float((ed.get("eye_l", 0) + ed.get("eye_r", 0)) / 2) if ed else float(input_eye_ratio.mean()),
                    brow=float(ed.get("brow", 0)) if ed else br,
                    face_found=True, brow_feat=bf, brow_d=db, pitch_meas=p_meas, lmk_crop=lmk_crop, src_lmk=source_lmk, bbox=self.last_bbox,
                    expr=ed, k_pitch_scale=self.k_ps, brow_k=self.brow_k, lmk=lmk,
                    me=dict(pitch=p_meas, yaw=y, roll=r, t=np.asarray(t).reshape(-1), scale=float(scale.ravel()[0]),
                            exp=np.asarray(exp).reshape(-1), kp=np.asarray(kp).reshape(-1)))   # motion_extractor 原始輸出（匯出資料用）
        return img_crop, out_crop, out_org, info


class StubExpr:
    """測試用假 Expr（真的在 flp_expr.py）：直接用 FLP ratio 當 target"""

    def update(self, lmk_crop, src_lmk):
        lip = float(calc_lip_close_ratio(lmk_crop[None]).ravel()[0])
        eye = calc_eye_close_ratio(lmk_crop[None]).ravel()
        c_s_lip = float(calc_lip_close_ratio(src_lmk[None]).ravel()[0])
        mouth = 0.0 if lip < 0.05 else min(lip / 0.6, 1.0)
        return dict(mouth=mouth, eye_l=float(eye[0]), eye_r=float(eye[1]), brow=0.0,
                    lip_ratio_target=c_s_lip if mouth == 0 else lip, eye_ratio_target=float(eye.mean()))


# ============================================================================
# R2 / R3 / R7 純 CPU 重播核心（直接對 frames.csv 原始欄位驗證所有開關與 One Euro 效果）
# ============================================================================
class HeadMathReplay:
    """用 frames.csv 的 i_pitch_raw / i_brow_feat / user_mouth / i_yaw_raw 離線重播 flp_head 核心數學。"""

    def __init__(self, params=None):
        self.params = dict(DEFAULTS)
        if params:
            self.params.update(params)
        self.bhist = []
        self.base_p = None
        self.f_p = None
        self.f_y = None
        self.brow_k = float(self.params.get("brow_pitch_k", 35.0))

    def _P(self, k):
        return float(self.params.get(k, DEFAULTS.get(k, 0.0)))

    def step(self, pitch_raw, brow_feat_val, user_mouth, yaw_raw=0.0, dt=1.0 / 30.0):
        p = float(pitch_raw)
        bf = float(brow_feat_val)
        um = float(user_mouth)
        y = float(yaw_raw)

        self.bhist = (self.bhist + [bf])[-45:]
        b0_p30 = float(np.percentile(self.bhist, 30))
        b0_med = float(np.median(self.bhist))
        dm = int(self._P("decouple_mode"))

        if dm == 0:
            db = max(bf - b0_p30, 0.0)
            p = p + self.brow_k * db
        elif dm == 1:
            db_med = max(bf - b0_med, 0.0)
            db_eff = 0.0 if db_med <= 0.015 else (db_med - 0.015)
            p = p + self.brow_k * db_eff
        else:
            db_med = max(bf - b0_med, 0.0)
            p = p - (0.194 * (db_med / 0.03))

        mpk = self._P("mouth_pitch_k")
        if mpk > 1e-4:
            p = p - mpk * max(0.0, um - 0.003)

        if self.base_p is None:
            self.base_p = p
        dp_raw = soft_limit((p - self.base_p) * self._P("rot_pitch"))

        sr = max(self._P("smooth_rot"), 0.1)
        if int(self._P("euro_preset")) == 1:
            mc_p, bt_p = EURO_V10_TABLE["p"]
            mc_y, bt_y = EURO_V10_TABLE["y"]
        else:
            mc_p, bt_p = (1.5 / sr, 0.05)
            mc_y, bt_y = (1.5 / sr, 0.05)

        if self.f_p is None:
            self.f_p = RealDtOneEuro(mc_p, bt_p)
            self.f_y = RealDtOneEuro(mc_y, bt_y)
        dp = self.f_p.process(dp_raw, dt=dt, min_cutoff=mc_p)
        dy = self.f_y.process(soft_limit(y * self._P("rot_yaw")), dt=dt, min_cutoff=mc_y)

        # R2: scale_comp 實際接線輸出
        sc = 1.0
        if int(self._P("scale_comp")) >= 1:
            sc = float(np.clip(1.0 + self._P("scale_pitch_k") * dp + self._P("scale_mouth_k") * max(0.0, um - 0.003), 0.85, 1.15))

        # R3: a1_pivot_comp 估算對 2D 臉中心 o_cy 的補償量（px）
        ty_comp = -self._P("a1_pivot_comp") * 0.0028 * dp
        return {"i_pitch": dp, "i_yaw": dy, "i_scale": sc, "ty_comp": ty_comp}
