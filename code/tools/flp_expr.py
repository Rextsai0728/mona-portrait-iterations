# -*- coding: utf-8 -*-
"""flp_expr.py — v7 表情個人化校正（模組 2，INTERFACE_v7.md）。只用 numpy，純 CPU。
FLP 203 點索引（從 FLP 原始碼 src/utils/utils.py、crop.py 確認）：
  左眼 0..23：上下 6/18、左右角 0/12；右眼 24..47：上下 30/42、左右角 24/36
  嘴角 48/66；內唇上下 90/102（calc_lip_close_ratio = |90-102| / |48-66|）
  眉毛：原始碼沒寫 → 第一次看到臉時自動找「眼睛上方、眼寬範圍內」的點（待實測確認）
  臉長：不用未確認的輪廓索引，用 眼中心-嘴中心距離 x 2.6 代替（額頭~下巴）
FLP retarget 格式（pipeline calc_combined_lip_ratio / calc_combined_eye_ratio）：
  lip : c_d_lip 純量（|90-102|/|48-66|），pipeline 自己接上 c_s_lip（原畫）→ 1x2
  eye : c_d_eye 純量（兩眼平均 上下/左右），pipeline 接上 c_s_eye 左右 → 1x3
  注意 1：pipe.run 原本傳 1x2 的 eye ratio，開 flag_eye_retargeting 會 reshape 失敗 → 要傳純量（本模組給的）
  注意 2：retarget 分支在 flag_relative_motion 時是 x_s + eyes_delta + lip_delta（丟掉姿勢/表情）。HeadRunner 要自己組：
     x_d_new 照常算，但嘴的 exp 索引 [6,12,14,17,19,20]、眼 [11,13,15,16,18] 用 x_s_info['exp']（原畫）
     → 再 + lip/eye delta → stitching。
"""
import json
import os
import time

import numpy as np

PROFILE_DIR = r"C:/td_envs/flp_tmp/profiles"
DEFAULT_PROFILE = {"mouth_closed": 0.003, "mouth_max": 0.13, "eye_open": 0.32, "eye_closed": 0.06,
                   "brow_rest": 0.115, "brow_max": 0.145, "brow_pitch_k": 35.0,
                   "calibrated": False}  # 預設值來自 5 段駕駛影片量測
# brow_pitch_k：FLP motion_extractor 會把「挑眉」讀成「抬頭」。校正①③量「pitch 變化 ÷ 眉高變化」（度/眉高比例），
# flp_head 用它把假 pitch 補回去。眉高比例＝flp_head.brow_feat（眼角中心到眉毛 ÷ 眼角到嘴角中心）。
K_MIN, K_MAX = 0.0, 120.0


def fit_brow_pitch_k(brow_feats, pitches, min_range=0.03):
    """pitch 對眉高做直線回歸，K = −斜率（挑眉讀成 pitch 變負 → K 正）。眉毛幾乎沒動 → None（沿用舊值）"""
    b = np.asarray(brow_feats, np.float64); p = np.asarray(pitches, np.float64)
    ok = np.isfinite(b) & np.isfinite(p)
    b, p = b[ok], p[ok]
    if len(b) < 6 or np.percentile(b, 90) - np.percentile(b, 10) < min_range:
        return None
    slope = float(np.polyfit(b, p, 1)[0])
    return float(min(max(-slope, K_MIN), K_MAX))
EYE_CLOSED_TARGET = 0.0   # FLP 眼 ratio：給 0 = 閉眼（待實測是否完全閉）
DEAD = 0.08
STEPS = [("mouth_closed", "① 放鬆、閉嘴、正視鏡頭"), ("mouth_max", "② 嘴巴張到最大"),
         ("brow_max", "③ 眉毛挑到最高"), ("eye_closed", "④ 閉上眼睛")]
STEP_SEC = 2.0


def _d(l, a, b):
    return float(np.linalg.norm(l[a] - l[b]))


def flp_lip_ratio(l):
    return _d(l, 90, 102) / (_d(l, 48, 66) + 1e-6)


def flp_eye_ratio(l):
    return (_d(l, 6, 18) / (_d(l, 0, 12) + 1e-6) + _d(l, 30, 42) / (_d(l, 24, 36) + 1e-6)) / 2


class Expr:
    def __init__(self, params, profile="default"):
        self.p = params
        self.prof = dict(DEFAULT_PROFILE)
        self.name = "default"
        self.brow_idx = None
        self.calib = None
        self.last = {}
        if profile:
            self.load(profile)

    # ---------- 量測 ----------
    def measure(self, lmk):
        l = np.asarray(lmk, np.float32).reshape(-1, 2)
        eye_c = (l[[0, 6, 12, 18]].mean(0) + l[[24, 30, 36, 42]].mean(0)) / 2
        mouth_c = (l[48] + l[66]) / 2
        em = float(np.linalg.norm(mouth_c - eye_c)) + 1e-6
        face_len = em * 2.6
        if self.brow_idx is None:
            eyes = set(range(48))
            top = l[:48, 1].min()
            x0, x1 = l[:48, 0].min(), l[:48, 0].max()
            cand = [i for i in range(len(l)) if i not in eyes and x0 <= l[i, 0] <= x1
                    and top - 0.9 * em < l[i, 1] < top - 0.08 * em]
            self.brow_idx = cand if len(cand) >= 4 else []
        brow = float(eye_c[1] - l[self.brow_idx, 1].mean()) / face_len if self.brow_idx else 0.0
        return {"mouth_ratio": _d(l, 90, 102) / face_len, "lip_flp": flp_lip_ratio(l),
                "eye_l": _d(l, 6, 18) / (_d(l, 0, 12) + 1e-6),
                "eye_r": _d(l, 30, 42) / (_d(l, 24, 36) + 1e-6), "brow_ratio": brow}

    @staticmethod
    def _norm(r, lo, hi, dead=DEAD):
        v = (r - lo) / (hi - lo) if abs(hi - lo) > 1e-6 else 0.0
        v = min(max(v, 0.0), 1.0)
        return 0.0 if v < dead else v

    # ---------- 每幀 ----------
    def update(self, lmk_crop, src_lmk):
        m = self.measure(lmk_crop)
        P = self.prof
        mouth = self._norm(m["mouth_ratio"], P["mouth_closed"], P["mouth_max"])
        # 眼：0 = 放鬆（原畫眼型），1 = 閉眼
        rng = P["eye_open"] - P["eye_closed"]
        eye_l = self._norm(P["eye_open"] - m["eye_l"], 0.0, rng)
        eye_r = self._norm(P["eye_open"] - m["eye_r"], 0.0, rng)
        brow = self._norm(m["brow_ratio"], P["brow_rest"], P["brow_max"])
        s = np.asarray(src_lmk, np.float32).reshape(-1, 2)
        src_lip, src_eye = flp_lip_ratio(s), flp_eye_ratio(s)
        km = float(self.p.get("exp_mouth", 1.0))
        ke = float(self.p.get("exp_eye", 1.0))
        mmax = float(self.p.get("mouth_max", 0.8))
        mg = float(self.p.get("mouth_gamma", 0.0))
        m_sc = min(max(mouth * km, 0.0), 1.5)
        m_eff = ((m_sc ** mg) if m_sc <= 1.0 else (1.0 + (m_sc - 1.0) * 0.5)) if (mg > 0.0 and abs(mg - 1.0) > 1e-3) else m_sc
        if float(self.p.get("mouth_close_lock", 0.0)) >= 0.5 and mouth <= 1e-6:
            # R4 修正：使用者處於閉嘴死區時，強制鎖定目標為原畫閉嘴比例，避免張嘴曲線或微噪聲造成微張
            lip_t = src_lip
        else:
            lip_t = src_lip + m_eff * (mmax - src_lip)
        blink = min(max((eye_l + eye_r) / 2 * ke, 0.0), 1.0)
        eye_t = src_eye + blink * (EYE_CLOSED_TARGET - src_eye)
        self.last = dict(mouth=mouth, eye_l=eye_l, eye_r=eye_r, brow=brow,
                         lip_ratio_target=float(max(lip_t, 0.0)), eye_ratio_target=float(max(eye_t, 0.0)),
                         raw=m, calibrated=bool(P.get("calibrated")), profile=self.name,
                         hint="" if P.get("calibrated") else "建議先校正")
        return self.last

    # ---------- 校正狀態機 ----------
    def calib_start(self, name=None):
        self.calib = {"step": 0, "t0": None, "samples": [], "missing": [], "name": name or self.name, "res": {}}

    @property
    def calibrating(self):
        return self.calib is not None

    def calib_step(self, lmk_crop, now=None):
        """每幀呼叫；回傳 (prompt_text, countdown 秒, done)"""
        if self.calib is None:
            return "", 0.0, True
        now = time.time() if now is None else now
        c = self.calib
        key, text = STEPS[c["step"]]
        if c["t0"] is None:
            c["t0"] = now
            if c["step"] == 0:
                self.brow_idx = None  # 正視時重找眉毛點
        if lmk_crop is not None:
            m = self.measure(lmk_crop)
            hm = getattr(self, "head_meas", None)   # flp_head 每格寫入 {brow_feat, pitch}（motion_extractor 原始 pitch）
            if hm:
                m["h_brow"], m["h_pitch"] = hm.get("brow_feat"), hm.get("pitch")
            c["samples"].append(m)
        left = STEP_SEC - (now - c["t0"])
        if left > 0:
            return text, left, False
        S = c["samples"][len(c["samples"]) // 3:] or c["samples"]  # 去掉前 1/3（反應時間）
        if len(c["samples"]) < 3:
            c["missing"].append(c["step"] + 1)
        elif S:
            def g(k):
                return [s[k] for s in S]
            hk = [(s["h_brow"], s["h_pitch"]) for s in c["samples"] if s.get("h_brow") is not None]
            if key in ("mouth_closed", "brow_max"):   # ① 放鬆 + ③ 挑眉 → 算 brow_pitch_k（用整段，含反應時間的過渡）
                c.setdefault("kpts", []).extend(hk)
            if key == "mouth_closed":
                c["res"].update(mouth_closed=float(np.median(g("mouth_ratio"))),
                                brow_rest=float(np.median(g("brow_ratio"))),
                                eye_open=float(np.median(g("eye_l") + g("eye_r"))))
            elif key == "mouth_max":
                c["res"]["mouth_max"] = float(np.percentile(g("mouth_ratio"), 90))
            elif key == "brow_max":
                c["res"]["brow_max"] = float(np.percentile(g("brow_ratio"), 90))
                kp = c.get("kpts", [])
                if kp:
                    kk = fit_brow_pitch_k(*zip(*kp))
                    if kk is not None:
                        c["res"]["brow_pitch_k"] = kk
            elif key == "eye_closed":
                c["res"]["eye_closed"] = float(np.median(g("eye_l") + g("eye_r")))
        c["step"] += 1
        c["t0"] = None
        c["samples"] = []
        if c["step"] >= len(STEPS):
            if c.get("missing"):
                ms = ",".join(str(x) for x in c["missing"])
                self.calib = None
                return f"校正失敗（步驟 {ms} 未偵測到臉），請重試", 0.0, True
            P = dict(DEFAULT_PROFILE)
            P.update(c["res"])
            if P["mouth_max"] <= P["mouth_closed"] + 0.02:
                P["mouth_max"] = P["mouth_closed"] + 0.1
            if P["brow_max"] <= P["brow_rest"] + 0.005:
                P["brow_max"] = P["brow_rest"] + 0.03
            if P["eye_closed"] >= P["eye_open"] - 0.03:
                P["eye_closed"] = P["eye_open"] * 0.3
            P["calibrated"] = True
            self.prof = P
            self.name = c["name"]
            self.calib = None
            self.save(self.name)
            return "校正完成", 0.0, True
        return STEPS[c["step"]][1], STEP_SEC, False

    # ---------- profiles ----------
    @staticmethod
    def list_profiles():
        if not os.path.isdir(PROFILE_DIR):
            return []
        return sorted(f[:-5] for f in os.listdir(PROFILE_DIR) if f.endswith(".json"))

    def save(self, name=None):
        name = name or self.name
        os.makedirs(PROFILE_DIR, exist_ok=True)
        with open(os.path.join(PROFILE_DIR, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(self.prof, f, ensure_ascii=False, indent=1)
        self.name = name
        return True

    def load(self, name):
        self.name = name
        path = os.path.join(PROFILE_DIR, name + ".json")
        if not os.path.isfile(path):
            self.prof = dict(DEFAULT_PROFILE)
            return False
        with open(path, encoding="utf-8") as f:
            P = dict(DEFAULT_PROFILE)
            P.update(json.load(f))
        self.prof = P
        return True
