# -*- coding: utf-8 -*-
"""
lp_engine.py — LivePortrait 互動肖像 v8「節點版」的 AI 引擎（Claude Code 2026-12-02；Claude 網頁版審查修正 12-03，標 [CW]）
只做 AI：找臉 → 穩定裁切 → FLP 動作萃取（原始值送 TD）→ 用 TD 傳回的控制值變形照片 → Spout 送回 TD。
平滑、增益、挑眉補償、嘴眼對應、校正、合成、特效全部在 TD 節點（motion / compose COMP）。
介面：C:/Users/21123/project7_switch/v8_nodes/INTERFACE_v8.md

  OSC → TD   127.0.0.1:7020  r_* / s_* / eng_*（每個 AI 格）
  OSC ← TD   127.0.0.1:7021  c_*（TD 每個 frame 送）
  Spout →    'LP_Engine'  RGBA（RGB = 變形後整張照片，A = 頭部分割遮罩）
  Spout ←    'TD_Camera'（--cam td）
  UDP 7010   文字指令：quit / reload <path> / recenter / snap <path> / seg 0|1
  UDP 7011   文字狀態：status <文字> / error <文字>
照片前處理 PNG：C:/td_envs/flp_tmp/lp_prep/{photo,clean_bg,zone,fill}.png（載入照片時寫一次）
用法（cwd 必須是 C:/FasterLivePortrait）：
  C:/FasterLivePortrait/venv/python.exe lp_engine.py --src C:/td_envs/flp_tmp/mona1024.jpg --cam td
"""
import argparse
import csv
import math
import random
import os
import shutil
import socket
import struct
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
EXTRA_SITE = r"C:\td_envs\flp_extra"
TEMP_DIR = r"C:\td_envs\flp_tmp"
PREP_DIR = os.path.join(TEMP_DIR, "lp_prep")
SPOUT_OUT = "LP_Engine"
SPOUT_IN = "TD_Camera"
GL_RGBA = 0x1908
LIP_IDX = [6, 12, 14, 17, 19, 20]
EYE_IDX = [11, 13, 15, 16, 18]
EXP_NAMES = ["e%02d%s" % (k, a) for k in range(21) for a in "xyz"]   # e00x … e20z（63 個）

# ==================== [GAZE1219] 眼神「看著觀眾」＋「更像原畫」開關（proposed 2026-12-19）====================
# 全部預設值＝現在的行為（不設任何環境變數、沒有 JSON 檔 → 跟 lp_engine.py 一模一樣）。
# 設定來源（後者蓋前者）：① 下面 GZ_DEFAULT ② 環境變數 LP_<大寫名稱>（例 LP_PITCH_DOWN_GAIN=0.4）
#                         ③ JSON 檔 LP_GAZE_JSON（預設 C:/td_envs/flp_tmp/gaze_1219.json），每秒檢查一次，改檔＝即時生效，不用重開引擎
# 參考：KwaiVGI/LivePortrait relative motion / animation_region（嘴 [6,12,14,17,19,20]、眼 [11,13,15,16,18]）、
#       PowerHouseMan/ComfyUI-AdvancedLivePortrait calc_fe（pupil_x/pupil_y 改 exp 第 11、15 點；eyes 改 11/13/15/16/1/2）
GZ_BROW = [1, 2]
GZ_MOUTH = list(LIP_IDX)
GZ_EYE = list(EYE_IDX)
GZ_OTHER = [i for i in range(21) if i not in GZ_BROW + GZ_MOUTH + GZ_EYE]
GZ_DEFAULT = {
    # --- 問題 1：眼神往下看 ---
    "pitch_down_gain": 1.0,   # 觀眾「低頭」那一側的點頭幅度倍率（0.3＝低頭只跟 30%；抬頭不受影響）
    "pitch_up_gain": 1.0,     # 觀眾「抬頭」那一側的倍率
    "pitch_down_max": 999.0,  # 低頭最多幾度（相對基準；例 6；999＝不限）
    "pitch_offset": 0.0,      # 有觀眾時整體加幾度（負＝抬頭，例 -4）；臉出現/消失 0.5 秒漸入漸出，沒人時＝原畫姿勢
    "gaze_lock": 0,           # 1＝眼睛 5 點（11,13,15,16,18）的表情差值強制歸 0＝眼球保持原畫眼神（TD 端 g_eye 本來就 ×0，這裡是保險）
    "gaze_x": 0.0,            # 固定眼球偏移（AdvancedLivePortrait pupil_x 單位，-15~15）
    "gaze_y": 0.0,            # 固定眼球偏移（pupil_y 單位，-15~15；正負方向以實測為準，見說明檔）
    "gaze_pitch_comp": 0.0,   # 頭往下點幾度，眼球就反向補多少 pupil_y（每度；例 0.8）＝頭低眼睛仍看著你
    "blink_deadzone": 0.0,    # 眨眼死區 0~0.9：閉眼量 < 此值當作沒閉（看螢幕時眼睛變小不再被當成半閉＝眼皮下垂）
    "eye_null": 0,            # 1＝眼皮 retarget 扣掉「原畫自己張眼度」的結果 → 沒眨眼時眼睛＝原畫，一點都不改
    # --- 問題 2：不夠像蒙娜麗莎 ---
    "lip_null": 0,            # 1＝嘴 retarget 扣掉「原畫自己嘴型」的結果 → 閉嘴時嘴型＝原畫微笑
    "exp_gain": 1.0,          # 全部 63 個表情差值倍率
    "exp_other_gain": 1.0,    # 「其他」點（0,3,4,5,7,8,9,10＝臉頰/輪廓/鼻）倍率；0＝只動嘴眉眼（類似 animation_region 只動 lip）
    "exp_brow_gain": 1.0,     # 眉 1,2 額外倍率（疊在 TD 的 Expbrow 上）
    "exp_mouth_gain": 1.0,    # 嘴 6,12,14,17,19,20 額外倍率（疊在 TD 的 Expmouth 上）
    "exp_limit": 0.5,         # 每個表情差值上限（原本 ±0.5；例 0.03 擋掉極端變形）
    "drive_mult": -1.0,       # 覆寫 driving_multiplier（<0＝用 cfg 的 1.0）；0.8＝整體動作（含頭）縮到 80%
}
GZ_JSON = os.environ.get("LP_GAZE_JSON", os.path.join(TEMP_DIR, "gaze_1219.json"))


def gz_load_env():
    d = dict(GZ_DEFAULT)
    for k, v in GZ_DEFAULT.items():
        e = os.environ.get("LP_" + k.upper())
        if e is not None:
            try:
                d[k] = type(v)(float(e))
            except ValueError:
                pass
    return d
# ==================== [GAZE1219] end ====================
# ==================== [HAIRNECK1219] 大轉頭側髮被切／歪頭長脖子 修正開關（2026-12-19 合併）====================
# 設定檔 C:/td_envs/flp_tmp/hairneck_1219.json（LP_HAIRNECK_JSON 可改；讀檔函式 hn_load 在 flp_bgsep.py）。
# 沒有這個檔、或 "enable": 0 → 跟 lp_engine.before_hairneck_1219.py 完全一樣。
#   roll_max / roll_pivot / roll_pivot_amt：每秒檢查、存檔 1 秒內生效。
#   hair_* / neck_clamp / bg_plate：去背前處理用 → 引擎偵測到改變會自動重新載入目前照片（畫面停 3~4 秒、會重新校正）。
# ==================== [HAIRNECK1219] end ====================
STATE = {"loading": 0, "waiting_camera": 1, "noface": 2, "running": 3, "error": 4, "waiting_photo": 5}


def say(msg):
    try:
        print(time.strftime("%H:%M:%S ") + msg, flush=True)
    except Exception:   # [審查] stdout 被關掉/導向失敗時不要讓整個引擎掛掉
        pass


# [審查] 量「經過多久」一律用 monotonic：系統校時（NTP）會讓 time.time() 往前/往後跳，
#        原本用 time.time() 的計時（FPS、看門狗、VideoCam 節拍）可能卡住幾小時。
mono = time.monotonic

_ERR_LAST = {}


def log_exc(tag, every=10.0):
    """[審查] 限速版 traceback：同一種錯誤 10 秒內只印一次完整 traceback，其餘只計數。
    原本 render/extract 每格出錯就 print_exc，8 fps × 8 小時可以把 log 灌到幾百 MB。"""
    et, ev = sys.exc_info()[:2]
    key = (tag, et.__name__ if et else "")
    t = mono()
    last, cnt = _ERR_LAST.get(key, (-1e9, 0))
    if t - last >= every:
        extra = f"（前 {every:.0f} 秒內同樣錯誤另有 {cnt} 次）" if cnt else ""
        say(f"[engine] {tag} 錯誤：{ev}{extra}")
        traceback.print_exc()
        _ERR_LAST[key] = (t, 0)
    else:
        _ERR_LAST[key] = (last, cnt + 1)


def exhibition_guard():
    """[審查] 展覽用：①不讓 Windows 睡眠/關螢幕 ②關掉主控台「快速編輯」。
    快速編輯開著時，有人點一下黑色視窗，print() 就會卡住 → 整個引擎停住直到按 Esc。"""
    if os.name != "nt":
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)   # ES_CONTINUOUS|SYSTEM|DISPLAY
        h = k32.GetStdHandle(-10)                                            # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if h and k32.GetConsoleMode(h, ctypes.byref(mode)):
            k32.SetConsoleMode(h, (mode.value & ~0x0040) | 0x0080)            # 去掉 QUICK_EDIT，保留 EXTENDED_FLAGS
    except Exception:
        pass


# ------------------------------------------------------------------ OSC（手寫，不需要額外套件）
def _pad(b):
    return b + b"\0" * (4 - len(b) % 4)


def osc_msg(addr, value):
    return _pad(addr.encode("ascii")) + _pad(b",f") + struct.pack(">f", float(value))


def osc_parse(data, out):
    """解析 OSC message / bundle → out[name] = float（name 去掉開頭 '/'）"""
    try:
        if data.startswith(b"#bundle"):
            i = 16
            while i + 4 <= len(data):
                n = struct.unpack(">i", data[i:i + 4])[0]
                # [審查] 壞封包的長度可能 ≤0 或超出封包：n=-4 時 i 不會前進 → 無窮迴圈，引擎直接卡死
                if n <= 0 or i + 4 + n > len(data):
                    break
                osc_parse(data[i + 4:i + 4 + n], out)
                i += 4 + n
            return
        e = data.index(b"\0")
        addr = data[:e].decode("ascii", "ignore")
        i = (e // 4 + 1) * 4
        e2 = data.index(b"\0", i)
        tags = data[i + 1:e2].decode("ascii", "ignore")
        i = (e2 // 4 + 1) * 4
        vals = []
        for t in tags:
            if t == "f":
                vals.append(struct.unpack(">f", data[i:i + 4])[0]); i += 4
            elif t == "i":
                vals.append(float(struct.unpack(">i", data[i:i + 4])[0])); i += 4
            elif t == "d":
                vals.append(struct.unpack(">d", data[i:i + 8])[0]); i += 8
            elif t == "h":
                vals.append(float(struct.unpack(">q", data[i:i + 8])[0])); i += 8
            else:
                break
        if not vals:
            return
        name = addr.lstrip("/").replace("/", "_")
        if not name.startswith("_"):      # 略過 /_samplerate 之類
            out[name] = vals[-1]          # 一個 message 多個值（timeslice 補格）→ 取最新
    except Exception:
        pass


class OscOut:
    def __init__(self, port):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addr = ("127.0.0.1", port)

    def send(self, d):
        # [CW] 刪掉沒啟用過的 --osc_bundle（預設關、TD 沒實測）。要開的話從舊版 lp_engine.py 搬回來。
        for k, v in d.items():
            try:
                self.s.sendto(osc_msg("/" + k, v), self.addr)
            except OSError:
                pass


class TextStatus:
    def __init__(self, port):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addr = ("127.0.0.1", port)
        self.last = {}
        self.err_t = None   # [CW] 最近一次送出「真的錯誤」的時間

    def send(self, kind, text, force=False):
        now = mono()   # [審查] monotonic
        k = (kind, text)
        if not force and self.last.get(kind) == k and now - self.last.get(kind + "_t", 0) < 1.0:
            return
        self.last[kind], self.last[kind + "_t"] = k, now
        if kind == "error":
            self.err_t = None if text == "none" else now
        try:
            self.s.sendto(f"{kind} {text}".encode("utf-8"), self.addr)
        except OSError:
            pass

    def tick(self, hold=10.0):
        """[CW] 錯誤字送出 hold 秒後沒有新錯誤 → 送 "error none"。
        原本只有換照片成功才送 none：一次偶發的 extract failed / camera black 會一整天掛在投影畫面的狀態字上。
        （TD 的 status_cb 收到 none 只清 compose 的 Statusextra，engine 的 Lasterror 會保留給工作人員看）"""
        if self.err_t is not None and mono() - self.err_t > hold:
            self.send("error", "none", True)


# ------------------------------------------------------------------ 攝影機來源
class Src(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.frame, self.seq, self.t_last = None, 0, 0.0
        self.lock = threading.Lock()
        self.alive, self.ok, self.info = True, True, ""
        self.rgb = False   # [審查] True＝frame 已是 RGB（SpoutCam），extract 可少做一次整張轉色

    def put(self, f):
        with self.lock:
            self.frame, self.seq, self.t_last = f, self.seq + 1, mono()   # [審查] monotonic

    def latest(self):
        with self.lock:
            return self.frame, self.seq, self.t_last


class SpoutCam(Src):
    def __init__(self, cv2, np, name, flip):
        super().__init__()
        self.cv2, self.np, self.name, self.flip = cv2, np, name, flip
        self.info = f"Spout '{name}'"
        self.rgb = True   # [審查] 直接給 RGB（原本 RGBA→BGR，extract 再 BGR→RGB，主執行緒每格多一次 720p 轉色）

    def run(self):
        import SpoutGL
        rx = SpoutGL.SpoutReceiver()
        try:
            rx.createOpenGL()
        except Exception:
            pass
        rx.setReceiverName(self.name)
        buf = None
        t_err = -1e9
        while self.alive:
            try:
                got = rx.receiveImage(buf, GL_RGBA, False, 0)
                if rx.isUpdated():
                    w, h = rx.getSenderWidth(), rx.getSenderHeight()
                    buf = self.np.zeros((h, w, 4), self.np.uint8) if w and h else None
                    say(f"[engine] 收到 Spout '{self.name}' {w}x{h}")
                    continue
                if got and buf is not None and buf.any():
                    img = buf[::-1] if self.flip else buf
                    self.put(self.cv2.cvtColor(img, self.cv2.COLOR_RGBA2RGB))   # [審查] RGB（cvtColor 會複製，buf 可安全重用）
                    try:
                        rx.waitFrameSync(self.name, 100)
                    except Exception:
                        time.sleep(0.01)
                else:
                    time.sleep(0.05)
            except Exception as e:
                if mono() - t_err > 10.0:   # [審查] 錯誤訊息限速（原本每 0.2 秒印一行，TD 關掉時 log 會一直長）
                    t_err = mono()
                    say(f"[engine] Spout 收圖錯誤：{e}")
                time.sleep(0.2)
        try:
            rx.releaseReceiver()
        except Exception:
            pass


class OpenCVCam(Src):
    """12/19：DirectShow 攝影機。給多個編號（例如 [OBS, 實體鏡頭]）時，
    畫面靜止 LP_CAM_STATIC 秒（預設 8，例如 OBS 虛擬相機沒啟動只有待機圖）或打不開 → 重開／換下一個。"""
    def __init__(self, cv2, index, names=None):
        super().__init__()
        self.cv2 = cv2
        self.cands = list(index) if isinstance(index, (list, tuple)) else [index]
        self.names = names or {}
        self.k = 0
        self.static_s = float(os.environ.get("LP_CAM_STATIC", "8"))
        self.mirror = os.environ.get("LP_CAM_MIRROR", "1") != "0"
        self._open()
        self.ok = self.cap.isOpened() or len(self.cands) > 1

    def _open(self):
        idx = self.cands[self.k % len(self.cands)]
        self.cap = self.cv2.VideoCapture(idx, self.cv2.CAP_DSHOW)
        self.info = f"OpenCV 攝影機 {idx} {self.names.get(idx, '')}（鏡像 {self.mirror}）"
        say(f"[engine] 開攝影機：{self.info} → {'ok' if self.cap.isOpened() else '打不開'}")

    def _next(self, why):
        try:
            self.cap.release()
        except Exception:
            pass
        if len(self.cands) > 1:
            self.k += 1
        say(f"[engine] 攝影機{why} → 重開／換來源")
        time.sleep(0.5)
        self._open()

    def run(self):
        last_sig, t_change, fails = None, mono(), 0
        while self.alive:
            ok, f = self.cap.read() if self.cap.isOpened() else (False, None)
            if ok and f is not None:
                fails = 0
                sig = self.cv2.resize(f, (64, 36), interpolation=self.cv2.INTER_NEAREST).astype("int16")   # 不平均 → 真鏡頭雜訊一定 >0；凍住/待機圖＝完全一樣
                if last_sig is None or abs(sig - last_sig).mean() > 0.01:
                    t_change = mono()
                last_sig = sig
                if self.mirror:   # 鏡像：觀眾往左、麗莎也往畫面左（LP_CAM_MIRROR=0 關掉）
                    f = f[:, ::-1].copy()
                self.put(f)
                if mono() - t_change > self.static_s:
                    self._next(f"畫面靜止 {self.static_s:.0f} 秒")
                    last_sig, t_change = None, mono()
            else:
                fails += 1
                time.sleep(0.05)
                if fails > 60:
                    self._next("讀不到畫面")
                    fails, last_sig, t_change = 0, None, mono()


class VideoCam(Src):
    """影片當攝影機：照影片 fps 真實時間播，播完重頭"""

    def __init__(self, cv2, path):
        super().__init__()
        self.cv2 = cv2
        self.cap = cv2.VideoCapture(path)
        self.ok = self.cap.isOpened()
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        self.info = f"影片 {path}"
        self.loops = 0

    def run(self):
        dt, nxt = 1.0 / self.fps, mono()   # [審查] monotonic：系統時間往回調時原本會 sleep 很久
        while self.alive:
            ok, f = self.cap.read()
            if not ok:
                self.loops += 1
                self.cap.set(self.cv2.CAP_PROP_POS_FRAMES, 0)
                if self.loops > 3 and self.cap.get(self.cv2.CAP_PROP_FRAME_COUNT) <= 0:
                    time.sleep(0.5)   # [審查] 壞影片讀不到任何格時不要 100% CPU 空轉
                continue
            self.put(f)
            nxt += dt
            s = nxt - mono()
            if s > 0:
                time.sleep(min(s, 1.0))
            else:
                nxt = mono()


# ------------------------------------------------------------------ 匿名觀眾紀錄
class VisitorLog:
    """[觀眾紀錄] 一位觀眾＝臉出現 → 臉消失超過 gap 秒。只記一行數字、不存任何影像。
    每個值最多存 cap 個樣本（reservoir 抽樣），6 小時記憶體固定。任何錯誤只 log，不影響引擎。"""
    KEYS = ("r_pitch", "r_yaw", "r_roll", "r_mouth", "eye", "r_brow")
    COLS = ["start", "dur_s", "frames", "pitch_p5", "pitch_p95", "yaw_p5", "yaw_p95", "roll_p5", "roll_p95",
            "mouth_p5", "mouth_max", "eye_p5", "eye_p95", "brow_p5", "brow_p95", "photo"]

    def __init__(self, folder, gap=3.0, min_s=2.0, cap=600):
        self.folder, self.gap, self.min_s, self.cap, self.cur = folder, gap, min_s, cap, None

    def tick(self, now, raw, face_on, t_lost, photo=""):
        try:
            if raw is not None:
                c = self.cur
                if c is None:
                    c = self.cur = {"t0": now, "t1": now, "n": 0, "mx": 0.0, "photo": photo,
                                    "wall": time.time(), "s": {k: [] for k in self.KEYS}}
                c["n"] += 1
                c["t1"] = now
                c["mx"] = max(c["mx"], raw.get("r_mouth", 0.0))
                v = dict(raw, eye=(raw.get("r_eye_l", 0.0) + raw.get("r_eye_r", 0.0)) / 2)
                j = c["n"] - 1 if c["n"] <= self.cap else random.randrange(c["n"])
                if j < self.cap:
                    for k in self.KEYS:
                        lst = c["s"][k]
                        if j < len(lst):
                            lst[j] = v.get(k, 0.0)
                        else:
                            lst.append(v.get(k, 0.0))
            elif self.cur is not None and not face_on and t_lost is not None and now - t_lost > self.gap:
                self.flush()
        except Exception:
            log_exc("觀眾紀錄")

    def flush(self):
        c, self.cur = self.cur, None
        if c is None or c["t1"] - c["t0"] < self.min_s:
            return   # 路過（< 2 秒）不記
        try:
            def pct(k, p):
                a = sorted(c["s"][k])
                return a[int(round(p * (len(a) - 1)))] if a else 0.0
            row = [time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(c["wall"])), "%.1f" % (c["t1"] - c["t0"]), c["n"]]
            for k in ("r_pitch", "r_yaw", "r_roll"):
                row += ["%.2f" % pct(k, .05), "%.2f" % pct(k, .95)]
            row += ["%.4f" % pct("r_mouth", .05), "%.4f" % c["mx"]]
            for k in ("eye", "r_brow"):
                row += ["%.4f" % pct(k, .05), "%.4f" % pct(k, .95)]
            row.append(c["photo"])
            os.makedirs(self.folder, exist_ok=True)
            path = os.path.join(self.folder, time.strftime("visitors_%Y%m%d.csv", time.localtime(c["wall"])))
            new = not os.path.isfile(path)
            with open(path, "a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(self.COLS)
                w.writerow(row)
            say("[engine] 觀眾紀錄：" + ",".join(str(x) for x in row))
        except Exception:
            log_exc("觀眾紀錄寫檔", every=0)


# ------------------------------------------------------------------ 主程式
def parse_args():
    ap = argparse.ArgumentParser(description="LivePortrait v8 節點版 AI 引擎")
    ap.add_argument("--flp", default="C:/FasterLivePortrait")
    ap.add_argument("--cfg", default="configs/trt_mp_infer.yaml")
    ap.add_argument("--src", default=os.path.join(TEMP_DIR, "mona1024.jpg"))
    ap.add_argument("--cam", default="td", help="td / 攝影機編號 / 影片路徑")
    ap.add_argument("--cam_flip", action="store_true")
    ap.add_argument("--out_flip", action="store_true")
    ap.add_argument("--osc_out", type=int, default=7020)
    ap.add_argument("--osc_in", type=int, default=7021)
    ap.add_argument("--ctrl", type=int, default=7010)
    ap.add_argument("--status", type=int, default=7011)
    ap.add_argument("--dri_scale", type=float, default=2.2)
    ap.add_argument("--max_dim", type=int, default=1024)
    ap.add_argument("--seg", type=int, default=1, help="1 = 每格 MediaPipe 頭部分割放 alpha")
    ap.add_argument("--redetect", type=int, default=10, help="每幾格重新偵測一次臉（判斷臉是否還在）")
    ap.add_argument("--max_frames", type=int, default=0, help="測試用：跑幾個 AI 格後結束")
    ap.add_argument("--no_spout", action="store_true", help="測試用：不開 Spout 送出")
    # [審查] 以下為新增選項（都不影響 OSC 頻道名 / 埠 / Spout 名稱）
    ap.add_argument("--roi_paste", type=int, default=1, help="1＝只在貼回遮罩範圍內做 paste_back＋只下載那一塊（結果相同、較快）；0＝原本整張")
    # [CW] 刪掉 --sync_ms / --osc_bundle / --prof_gpu（預設都關、展場不用）。啟動前先確認 launcher/測試腳本沒有傳這 3 個參數。
    ap.add_argument("--td_timeout", type=float, default=30.0, help="收過 TD 控制值後，控制值和攝影機都斷這麼多秒 → 視為 TD 已關，引擎結束（0＝關閉）")
    ap.add_argument("--face_reset", type=float, default=1.5, help="臉消失超過幾秒，重新出現時重建裁切框（要小於 TD 重抓基準的 2 秒）")
    ap.add_argument("--visitor_log", type=int, default=1, help="1＝每位觀眾結束記一行數字到 flp_tmp/visitor_log/visitors_日期.csv（不存影像）")
    return ap.parse_args()


def main():
    args = parse_args()
    os.makedirs(PREP_DIR, exist_ok=True)
    ctrl = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ctrl.bind(("127.0.0.1", args.ctrl))
    except OSError as e:
        say(f"[engine] UDP {args.ctrl} 已被占用（已經有一個引擎/bridge 在跑？）{e}")
        os._exit(2)
    ctrl.setblocking(False)
    exhibition_guard()   # [審查] 防睡眠＋關快速編輯
    cin = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cin.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
    try:
        cin.bind(("127.0.0.1", args.osc_in))
    except OSError as e:   # [審查] 原本沒包：7021 被占用時直接噴 traceback，TD 端看不到原因
        say(f"[engine] UDP {args.osc_in}（TD 控制值）已被占用：{e}")
        os._exit(2)
    cin.settimeout(0.2)
    # TD 的 oscoutCHOP 每格送 ~1.6KB；如果沒人讀、緩衝區滿了 TD 會凍住 → 從一開始就用獨立執行緒一直讀
    ctl, ctl_lock, ctl_t, ctl_n = {}, threading.Lock(), [0.0], [0]

    def ctl_reader():
        while True:
            try:
                data = cin.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                time.sleep(0.05)
                continue
            d = {}
            osc_parse(data, d)
            # [審查] NaN/inf 直接丟掉（保留上一個好值）
            upd = {k[2:]: v for k, v in d.items() if k.startswith("c_") and math.isfinite(v)}
            ctl_n[0] += 1
            if upd:
                with ctl_lock:
                    ctl.update(upd)
                ctl_t[0] = mono()   # [審查] 給 TD 看門狗用
    threading.Thread(target=ctl_reader, daemon=True).start()
    osc = OscOut(args.osc_out)
    txt = TextStatus(args.status)
    eng = {"eng_state": STATE["loading"], "eng_fps": 0.0, "eng_ms": 0.0, "eng_frame": 0, "eng_photo_ver": 0,
           "eng_cam": 0.0,   # eng_cam：0 正常 1 畫面凍住（OBS 虛擬攝影機沒啟動 / cam 節點卡住）2 全黑
           # [CW] 新增頻道（舊頻道名都沒動）：照片載入「失敗」次數＋原因 1 照片裡沒臉 2 讀檔/前處理出錯 3 檔案不存在
           #      gallery 用它判斷壞照片，取代比對 Lasterror 字串（會被其他錯誤蓋掉、同一張連續失敗字串一樣看不出來）
           "eng_photo_fail": 0, "eng_photo_err": 0}
    osc.send(eng)
    txt.send("status", "loading_models", True)
    say(f"[engine] 啟動：{' '.join(sys.argv[1:])}")

    flp = os.path.abspath(args.flp)
    os.chdir(flp)
    sys.path.insert(0, flp)
    sys.path.insert(0, HERE)
    if os.path.isdir(EXTRA_SITE):
        sys.path.append(EXTRA_SITE)
    import cv2
    import numpy as np
    import torch
    from omegaconf import OmegaConf
    from src.pipelines.faster_live_portrait_pipeline import FasterLivePortraitPipeline
    from src.utils.crop import crop_image_by_bbox, paste_back_pytorch
    try:   # [審查] ROI 貼回要用 FLP 自己的 warp 函式（只 import，不改 FLP）
        from src.utils.crop import _transform_img_torch
    except Exception:
        _transform_img_torch = None
        args.roi_paste = 0
    from src.utils.utils import get_rotation_matrix
    from flp_head import HeadRunner, brow_feat
    from flp_expr import Expr, flp_lip_ratio, flp_eye_ratio
    from flp_bgsep import BgSep   # [CW] _find_mask_ori 沒用到，拿掉
    from flp_bgsep import hn_load, hn_prep_sig, HN_DEFAULT, HN_JSON as HN_JSON_PATH   # [HAIRNECK1219]

    cfg = OmegaConf.load(args.cfg)
    ip, cp = cfg.infer_params, cfg.crop_params
    ip.flag_pasteback = ip.flag_relative_motion = ip.flag_stitching = ip.flag_normalize_lip = ip.flag_do_crop = True
    ip.source_max_dim = args.max_dim
    ip.flag_crop_driving_video = True
    cp.dri_scale = args.dri_scale
    t0 = time.time()
    try:
        pipe = FasterLivePortraitPipeline(cfg=cfg, is_animal=False)
    except Exception as e:
        traceback.print_exc()
        eng["eng_state"] = STATE["error"]; osc.send(eng); txt.send("error", f"model load failed: {e}", True)
        time.sleep(1); os._exit(1)
    say(f"[engine] 模型載入 {time.time() - t0:.1f} 秒")

    hr = HeadRunner(pipe, {})          # 只借用它的「穩定裁切框」
    meas = Expr({}, profile=None)      # 只借用它的 measure()
    bg = BgSep({"bgsep_method": "seg", "bg_fill": 1.0})
    S = {"img_src": None, "src_info": None, "alpha_full": None,
         "seg": int(args.seg), "x_s_info": None, "src_lip": 0.0, "src_eye": 0.0,
         # [審查] seg_ver＝遮罩版本（換照片 / 切 seg 就 +1，舊遮罩作廢）；
         #        I_gpu＝照片的 GPU 張量（每張照片只上傳一次）；proi＝貼回範圍；base_rgba＝CPU 上的整張底圖
         # [CW] 刪掉 src / n / good / good_idx：失敗後不再「還原舊照片」（見 _load_source 說明），不需要兩個暫存檔輪流
         "seg_ver": 0, "I_gpu": None, "proi": None, "base_rgba": None,
         "t_face_lost": None, "last_raw": {}}
    seg_lock = threading.Lock()   # [審查] bg（MediaPipe 圖＋roi 等欄位）同一時間只能一個執行緒用

    def recenter():
        hr.box = None
        hr._need_size0 = True
        pipe.src_lmk_pre = None

    def write_png(name, img):
        """[審查] 先寫暫存檔再 os.replace：TD 剛好在讀時不會讀到寫一半的 PNG（Windows 檔案被占用時退回直接寫）"""
        dst = os.path.join(PREP_DIR, name)
        tmp = os.path.join(PREP_DIR, "_tmp_" + name)
        if not cv2.imwrite(tmp, img):
            raise IOError(f"imwrite failed: {tmp}")
        for _ in range(5):
            try:
                os.replace(tmp, dst)
                return
            except OSError:
                time.sleep(0.05)
        cv2.imwrite(dst, img)

    # ---------------- 照片 ----------------
    def photo_fail(code, msg):
        """[CW] 照片載入失敗：eng_photo_fail +1、eng_photo_err＝原因（1 沒臉 2 出錯 3 檔案不存在），並送文字錯誤（給人看）"""
        eng["eng_photo_fail"] += 1
        eng["eng_photo_err"] = code
        osc.send({"eng_photo_fail": eng["eng_photo_fail"], "eng_photo_err": code})   # 馬上送，不等 0.1 秒那一輪
        txt.send("error", msg[:200], True)

    def load_source(path):
        """[審查] 外面包一層：任何例外都不能讓主迴圈死掉；失敗時舊照片繼續跑"""
        path = path.strip().strip('"')
        try:   # [HAIRNECK1219] 記下這次載入用的去背設定指紋（主迴圈比對用；失敗也記，避免一直重試）
            S["hn_sig_tried"] = hn_prep_sig(hn_load()[0])
        except Exception:
            S["hn_sig_tried"] = "off"
        prev_state = eng["eng_state"]
        eng["eng_state"] = STATE["waiting_photo"]; osc.send(eng)
        try:
            ok = _load_source(path)
        except Exception as e:
            log_exc("載入照片", every=0)
            photo_fail(2, f"photo load failed: {os.path.basename(path)} {e}")
            ok = False
        if ok:
            S["src_name"] = os.path.basename(path)   # [觀眾紀錄] 只記照片檔名
            S["src_path"] = path                     # [HAIRNECK1219] 設定改了要重新載入同一張
        if not ok and S["src_info"] is not None:
            eng["eng_state"] = prev_state   # [審查] 換照片失敗但舊照片還在 → 不要卡在「等照片」
        return ok

    def rescue_photo(p_src):
        """[照片救援][CW 改寫] FLP 用預設門檻找不到臉時：
        ① 換成低門檻(0.3)、最多 4 張臉的 FaceMesh，再「補邊 0% / 30% / 70% 後找臉、座標扣回原圖」。
           補邊只用在找臉：FLP 拿到的還是原照片 → 輸出尺寸不變、四周不會出現拉長條紋（原本把補邊後的圖當新照片）。
        ② 分塊找臉（2x2→3x3→4x4→6x6，找到就停）→ 以最大的臉為中心裁 3:4 → 這張才當新照片。
        成功回傳 pipe 已 prepare 好的路徑，全失敗回傳 None。fa.face_mesh / fa.predict 一定在 finally 換回來。"""
        fa = pipe.model_dict["face_analysis"]   # trt_mp_infer.yaml → MediaPipeFaceModel（FaceMesh，最多 1 張臉）
        if not hasattr(fa, "face_mesh"):
            return None
        img = cv2.imdecode(np.fromfile(p_src, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return None
        if S.get("mesh_low") is None:
            import mediapipe as mp
            S["mesh_low"] = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=4,
                                                            refine_landmarks=True, min_detection_confidence=0.3)
        mesh0, pred0 = fa.face_mesh, fa.predict   # pred0＝原本的 bound method（裡面用 self.face_mesh）

        def area(lm):
            return float(np.ptp(lm[:, 0]) * np.ptp(lm[:, 1]))

        def detect(im, pad_k=0.0):
            """找臉（用目前的 fa.face_mesh）；pad_k>0 先四周補邊再找，座標扣回 im 的座標。大臉排最前面。"""
            p = int(max(im.shape[:2]) * pad_k)
            big = cv2.copyMakeBorder(im, p, p, p, p, cv2.BORDER_REPLICATE) if p else im
            out = []
            for lm in pred0(big):
                lm = np.array(lm, copy=True)
                lm[:, :2] -= p
                out.append(lm)
            return sorted(out, key=area, reverse=True)

        def prepare(path, pad_k, why):
            fa.predict = lambda im, *a, **k: detect(im, pad_k)   # 只在這次 prepare_source 裡替換
            try:
                ok = pipe.prepare_source(path, realtime=True) and pipe.src_infos
            finally:
                fa.__dict__.pop("predict", None)                 # 拿掉替身 → 回到 class 的 predict
            if ok:
                say(f"[engine] 照片救援成功：{why}")
            return path if ok else None

        try:
            fa.face_mesh = S["mesh_low"]
            for k in (0.0, 0.3, 0.7):
                r = prepare(p_src, k, "降低找臉門檻" + ("（找臉時補邊 %d%%，照片本身不變）" % (k * 100) if k else ""))
                if r:
                    return r
            h, w = img.shape[:2]
            best = None
            for n in (2, 3, 4, 6):                 # 臉越小要切越細；分塊越小，臉在偵測器(128px)裡就越大
                tw, th_ = min(w, int(w / n * 1.5)), min(h, int(h / n * 1.5))
                for gy in range(n):
                    for gx in range(n):
                        x0, y0 = (w - tw) * gx // (n - 1), (h - th_) * gy // (n - 1)
                        faces = detect(np.ascontiguousarray(img[y0:y0 + th_, x0:x0 + tw]))
                        if faces and (best is None or area(faces[0]) > best[0]):   # 多人時取最大的臉
                            (bx0, by0), (bx1, by1) = faces[0][:, :2].min(0), faces[0][:, :2].max(0)
                            best = (area(faces[0]), bx0 + x0, by0 + y0, bx1 + x0, by1 + y0)
                if best is not None:
                    break                          # 這一層找到就停：更細的分塊只會找到更小的臉，白花 1–2 秒
            if best is None:
                return None
            _, bx0, by0, bx1, by1 = best
            fw, fh = bx1 - bx0, by1 - by0
            cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2 + fh * 0.15
            cw = max(fw, fh) * 3.0              # 臉約佔裁切寬 1/3（跟蒙娜麗莎差不多）
            ch = cw * 4 / 3                      # 直幅 3:4 肖像
            if cw > w:                          # 裁切框比照片大 → 縮成照片寬，維持 3:4
                cw, ch = float(w), w * 4 / 3
            if ch > h:
                ch, cw = float(h), min(float(w), h * 3 / 4)
            # 框整個放在照片裡面（不補邊，避免拉出條紋）：超出就往內推
            x0 = int(round(min(max(cx - cw / 2, 0), w - cw)))
            y0 = int(round(min(max(cy - ch * 0.45, 0), h - ch)))
            crop = img[y0:y0 + int(ch), x0:x0 + int(cw)]
            if crop.shape[0] < 512:               # 太小 → 放大到至少 512 高
                s = 512.0 / crop.shape[0]
                say(f"[engine] ⚠ 照片裡的臉很小（{fw:.0f}px），裁切後放大 {s:.1f} 倍，畫面會比較糊，建議換解析度高的照片")
                crop = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
            p_fix = os.path.join(TEMP_DIR, "engine_src_fix.png")
            cv2.imencode(".png", crop)[1].tofile(p_fix)
            return prepare(p_fix, 0.0, f"分塊找臉後裁切放大（{crop.shape[1]}x{crop.shape[0]}）")
        except Exception:
            log_exc("照片救援", every=0)
            return None
        finally:
            fa.face_mesh = mesh0
            fa.__dict__.pop("predict", None)

    def _load_source(path):
        if not os.path.isfile(path):
            photo_fail(3, f"photo not found: {path}")
            return False
        # [CW] 只用一個暫存檔名。原本「失敗 → 用 S['good'] 再 prepare 一次舊照片」可以刪掉：
        #      render 只讀 S[...]（img_src / src_info / I_gpu…），從不讀 pipe.src_imgs / pipe.src_infos，
        #      所以 prepare_source 失敗把 pipe.src_* 清空不影響舊照片繼續跑；暫存檔在 prepare 完之後也不會再被讀。
        #      （原本的還原還有個坑：救援成功的照片要低門檻才找得到臉，還原時已換回預設門檻 → 還原一定失敗）
        p2 = os.path.join(TEMP_DIR, "engine_src" + (os.path.splitext(path)[1].lower() or ".png"))
        shutil.copyfile(path, p2)   # 中文路徑 → ASCII 暫存
        t = time.time()
        if not (pipe.prepare_source(p2, realtime=True) and pipe.src_infos) and not rescue_photo(p2):
            photo_fail(1, f"no face in photo: {os.path.basename(path)}")
            return False
        img = pipe.src_imgs[0]
        info = pipe.src_infos[0]
        x_s_info, source_lmk = info[0][0], info[0][1]
        h, w = img.shape[:2]
        # [CW] 新照片要用的東西「全部先算好放在 new」，最後一次換進 S。
        #      原本邊算邊寫 S：如果 prep_paste 中途出錯（例如 GPU 記憶體不足），S 會變成「新照片的 src_info
        #      ＋舊照片的 I_gpu/proi」→ 之後每一格 render 都出錯、肖像永久凍住。現在出錯 → S 完全沒動、舊照片照跑。
        new = dict(img_src=img, src_info=info, x_s_info=x_s_info,
                   src_lip=float(flp_lip_ratio(source_lmk)), src_eye=float(flp_eye_ratio(source_lmk)),
                   alpha_full=np.full((h, w), 255, np.uint8))
        new.update(prep_paste(img, info[0]))   # [審查] GPU 照片張量、貼回範圍只算一次
        # [審查] 先把遮罩版本 +1 並拿到 seg_lock：背景執行緒手上舊照片的遮罩工作會作廢，
        #        而且 bg.prepare 和 _seg_frame 不會同時用同一個 MediaPipe 物件（不是 thread-safe）。
        S["seg_ver"] += 1
        with seg_lock:
            S.update(new)                          # ← 從這一行起引擎就在用新照片
            eng["s_lip"], eng["s_eye"] = new["src_lip"], new["src_eye"]   # 跟 eng_* 一起每 0.1 秒送
            # ---- 前處理 PNG（給 TD compose）。[CW] 這段之後任何錯誤都不往外丟：引擎已經換成新照片了，
            #      一定要讓 eng_photo_ver +1，TD 才會跟著換（不然 TD 會用舊照片的 PNG 合新照片）
            try:
                S["roll_pivot_c"] = None   # [HAIRNECK1219] 新照片 → 歪頭支點重算
                bg.prepare(img, info)
                rx0, ry0, rx1, ry1 = bg.roi

                def full(small):
                    a = np.zeros((h, w), np.float32)
                    a[ry0:ry1, rx0:rx1] = cv2.resize(small.astype(np.float32), (rx1 - rx0, ry1 - ry0), interpolation=cv2.INTER_LINEAR)
                    return (np.clip(a, 0, 1) * 255).astype(np.uint8)
                write_png("clean_bg.png", cv2.cvtColor(bg.clean_u8, cv2.COLOR_RGB2BGR))
                write_png("zone.png", full(bg.vfade_s * bg.mo_s))
                write_png("fill.png", full(bg.fill_s))
            except Exception as e:
                log_exc("背景前處理", every=0)
                bg.ready = False
                say(f"[engine] ⚠ 背景前處理失敗（TD 只能用原圖）：{e}")
                # [審查] 原本失敗時舊照片的 clean_bg/zone/fill 還留著 → TD 會把「舊照片的背景」合到新照片上。
                #        改寫成中性的：clean_bg＝新照片、zone 全白、fill 全黑 → TD 合成結果＝引擎原圖。
                try:
                    write_png("clean_bg.png", cv2.cvtColor(np.ascontiguousarray(img[..., :3]), cv2.COLOR_RGB2BGR))
                    write_png("zone.png", np.full((h, w), 255, np.uint8))
                    write_png("fill.png", np.zeros((h, w), np.uint8))
                except Exception:
                    log_exc("寫備用前處理圖", every=0)
            try:
                write_png("photo.png", cv2.cvtColor(np.ascontiguousarray(img[..., :3]), cv2.COLOR_RGB2BGR))
            except Exception:
                log_exc("寫 photo.png", every=0)
        eng["eng_photo_ver"] += 1   # PNG 全部寫完才 +1，TD 看到新版本時檔案一定是完整的
        recenter()
        S["last_out"] = None
        try:
            torch.cuda.empty_cache()   # [審查] 換照片後把舊照片的 GPU 張量還回去，4GB 卡長時間反覆換照片時減少碎片
        except Exception:
            pass
        say(f"[engine] 照片 {path} → {w}x{h}，前處理 {time.time() - t:.2f} 秒；s_lip {new['src_lip']:.4f} s_eye {new['src_eye']:.3f}")
        txt.send("error", "none", True)
        return True

    def prep_paste(img, info0):
        """[審查] 每張照片做一次：①照片上傳成 GPU 張量（原本每格 render 都重新上傳一次 ~2 MB）
        ②算出貼回遮罩 mask_ori>0 的外框 proi（之後每格只在這塊做 warp/混合/下載）
        ③CPU 上的整張 RGBA 底圖（框外的像素永遠等於原照片）
        [CW] 改成「回傳 dict」不直接寫 S（讓 _load_source 可以全部算完再一次換）"""
        h, w = img.shape[:2]
        out = {"I_gpu": torch.from_numpy(np.ascontiguousarray(img)).to(pipe.device).float(), "proi": None}
        mask = info0[8]
        if mask is not None:
            mm = mask if mask.dim() == 2 else mask.amax(dim=2)
            ys = torch.nonzero(mm.amax(dim=1) > 0).flatten()
            xs = torch.nonzero(mm.amax(dim=0) > 0).flatten()
            if len(ys) and len(xs):
                out["proi"] = (int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1)
        base = np.empty((h, w, 4), np.uint8)
        base[..., :3] = img[..., :3]
        base[..., 3] = 255
        out["base_rgba"] = base
        return out

    load_source(args.src)

    # ---------------- 攝影機 ----------------
    if args.cam.lower() == "td":
        cam = SpoutCam(cv2, np, SPOUT_IN, args.cam_flip)
    elif args.cam.isdigit():
        cam = OpenCVCam(cv2, int(args.cam))
    elif args.cam.lower() == "obs":   # 12/19 用名字找 OBS Virtual Camera；沒裝 OBS／沒啟動 → 自動改用實體鏡頭
        cands, names = [], {}
        try:
            import subprocess, re
            r = subprocess.run(["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                               capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=10,
                               creationflags=0x08000000)
            vids = re.findall(r'"([^"]+)" \(video\)', r.stderr)
            names = {i: n for i, n in enumerate(vids)}
            obs = [i for i, n in enumerate(vids) if "obs virtual camera" in n.lower()]
            phys = [i for i, n in enumerate(vids) if "obs" not in n.lower() and "virtual" not in n.lower()]
            cands = obs[:1] + phys[:1]
            say(f"[engine] DirectShow 裝置 {vids} → 順序 {cands}（先 OBS，再實體鏡頭）")
        except Exception as e:
            say(f"[engine] 找裝置失敗（沒有 ffmpeg？）→ 試 1、0：{e}")
        cam = OpenCVCam(cv2, cands or [1, 0], names)
    else:
        cam = VideoCam(cv2, args.cam)
    if cam.ok:
        cam.start()
    say(f"[engine] 輸入：{cam.info}（ok={cam.ok}）")

    # ---------------- Spout 送出 ----------------
    # [CW] 刪掉開頭那份重複的「建立 sender」：sender=None、t_retry=-1e9 → 第一次 spout_send 就會建立（同一段程式只留一份）
    sender = None
    sp = {"fail": 0, "t_retry": -1e9}

    def make_sender():
        import SpoutGL
        snd = SpoutGL.SpoutSender()
        if not snd.createOpenGL():
            raise RuntimeError("createOpenGL failed")
        snd.setSenderName(SPOUT_OUT)
        return snd

    def spout_send(rgba):
        # [審查] 原本 sendImage 失敗（驅動重置、OpenGL 內容遺失）完全沒檢查 → TD 畫面永久凍結。
        #        連續失敗 30 次就釋放重建（最多每 5 秒試一次）；sender 啟動失敗也會定期重試。
        nonlocal sender
        if args.no_spout:
            return
        if sender is None:
            if mono() - sp["t_retry"] < 5.0:
                return
            sp["t_retry"] = mono()
            try:
                sender = make_sender()
                say(f"[engine] Spout 送出 '{SPOUT_OUT}'")
            except Exception as e:
                sender = None
                txt.send("error", f"spout sender failed: {e}")
                return
        buf = np.ascontiguousarray(rgba[::-1] if args.out_flip else rgba)
        if sp.get("bytes"):
            ok = sender.sendImage(buf.tobytes(), buf.shape[1], buf.shape[0], GL_RGBA, False, 0)
        else:
            try:   # [審查] 直接給 ndarray，省一次 2.8 MB 的 tobytes() 複製；這版 SpoutGL 不收就自動退回 bytes
                ok = sender.sendImage(buf, buf.shape[1], buf.shape[0], GL_RGBA, False, 0)
            except TypeError:
                sp["bytes"] = True
                ok = sender.sendImage(buf.tobytes(), buf.shape[1], buf.shape[0], GL_RGBA, False, 0)
        sender.setFrameSync(SPOUT_OUT)
        if ok is False:
            sp["fail"] += 1
            if sp["fail"] >= 30:
                say("[engine] Spout 送出連續失敗 → 重建 sender")
                try:
                    sender.releaseSender()
                except Exception:
                    pass
                sender, sp["fail"], sp["t_retry"] = None, 0, 0.0
        else:
            sp["fail"] = 0

    # ---------------- 控制值（TD → 引擎；ctl_reader 執行緒一直在收）----------------
    # [審查] 控制值合理範圍：TD 那邊算錯（例如除以 0 變成 1e30）時，變形不會爆掉成雜訊畫面
    LIM = {"pitch": 90, "yaw": 90, "roll": 90, "bpitch": 90, "byaw": 90, "broll": 90,
           "tx": 1.0, "ty": 1.0, "lip": 1.0, "eye": 1.0}

    def C(k, default=0.0):
        v = ctl.get(k)
        if v is None or not math.isfinite(v):
            return default
        lim = LIM.get(k, 0.5 if k.startswith("e") else None)   # 表情差值 ±0.5（正常 < ±0.1）
        return float(v) if lim is None else float(min(max(v, -lim), lim))

    # ---------------- 一格：萃取原始值 ----------------
    fcount = [0]

    def lmk_ok(lmk, shape):
        """[審查] 追蹤中的 landmark 合理性檢查（幾乎不花時間）。
        原本兩次偵測之間（最多 redetect-1＝9 格 ≈1 秒）臉離開畫面時，landmark 模型會在空白處繼續「追」，
        送出 r_face=1 和亂跳的角度 → 肖像抽動。這裡：點跑出畫面、框太小、或大小一格內暴變 → 當作沒臉。"""
        if not np.all(np.isfinite(lmk)):
            return False
        h, w = shape[:2]
        x0, y0 = lmk[:, 0].min(), lmk[:, 1].min()
        x1, y1 = lmk[:, 0].max(), lmk[:, 1].max()
        size = max(x1 - x0, y1 - y0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if size < 24 or not (0 <= cx < w and 0 <= cy < h):
            return False
        prev = S.get("lmk_size")
        S["lmk_size"] = size
        if prev and not (0.6 < size / prev < 1.6):
            return False
        return True

    def extract(frame, is_rgb=False):
        """回傳 raw dict（r_*），沒臉回 None"""
        # [審查] SpoutCam 直接給 RGB；BGR 只有在要做臉偵測（每 redetect 格一次）時才轉
        img_rgb = frame if is_rgb else cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        fcount[0] += 1
        check = pipe.src_lmk_pre is None or (args.redetect > 0 and fcount[0] % args.redetect == 0)
        if check:
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR) if is_rgb else frame
            faces = pipe.model_dict["face_analysis"].predict(frame_bgr)   # FLP 已照大小排序：faces[0]＝最大的臉
            if len(faces) == 0:
                pipe.src_lmk_pre = None
                return None
            if pipe.src_lmk_pre is None:
                lmk = pipe.model_dict["landmark"].predict(img_rgb, faces[0])
            else:
                lmk = pipe.model_dict["landmark"].predict(img_rgb, pipe.src_lmk_pre)
        else:
            lmk = pipe.model_dict["landmark"].predict(img_rgb, pipe.src_lmk_pre)
        if not lmk_ok(lmk, img_rgb.shape):
            pipe.src_lmk_pre = None   # [審查] 下一格強制重新偵測
            S["lmk_size"] = None
            return None
        pipe.src_lmk_pre = lmk.copy()
        hr._update_box(lmk)
        cx, cy, s = hr.box
        gb = [cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2]
        ret = crop_image_by_bbox(img_rgb, gb, lmk=lmk, dsize=512, flag_rot=False, borderValue=(0, 0, 0))
        lmk_crop = ret["lmk_crop"]
        img_crop = cv2.resize(ret["img_crop"], (256, 256))
        pitch, yaw, roll, t, exp, scale, kp = pipe.model_dict["motion_extractor"].predict(img_crop)
        m = meas.measure(lmk_crop)
        r = {"r_face": 1.0, "r_pitch": float(np.ravel(pitch)[0]), "r_yaw": float(np.ravel(yaw)[0]),
             "r_roll": float(np.ravel(roll)[0])}
        tt = np.asarray(t, np.float64).reshape(-1)
        r["r_tx"], r["r_ty"] = float(tt[0]), float(tt[1])
        r["r_scale"] = float(np.ravel(scale)[0])
        r["r_mouth"], r["r_eye_l"], r["r_eye_r"] = float(m["mouth_ratio"]), float(m["eye_l"]), float(m["eye_r"])
        r["r_brow"] = float(brow_feat(lmk_crop))
        ex = np.asarray(exp, np.float64).reshape(-1)
        for i, n in enumerate(EXP_NAMES):
            r["r_" + n] = float(ex[i])
        # [審查] NaN/inf 不能送給 TD：Filter CHOP（one euro）吃到一次 NaN 之後會一直輸出 NaN，肖像永久卡住。
        #        角度壞掉 → 整格當作沒臉；其他值壞掉 → 用上一個好值。
        if not all(math.isfinite(r[k]) for k in ("r_pitch", "r_yaw", "r_roll")):
            return None
        last = S["last_raw"]
        for k, v in r.items():
            if not math.isfinite(v):
                r[k] = last.get(k, 0.0)
        S["last_raw"] = r
        return r

    # ---------------- [GAZE1219] 設定（環境變數＋JSON 熱更新）與工具 ----------------
    gz = {"cfg": gz_load_env(), "t_chk": -9.0, "mtime": "init", "null": {}, "w": 0.0, "t_w": None}

    def gz_get():
        now = mono()
        if now - gz["t_chk"] > 1.0:
            gz["t_chk"] = now
            try:
                mt = os.path.getmtime(GZ_JSON) if os.path.isfile(GZ_JSON) else None
                if mt != gz["mtime"]:
                    gz["mtime"] = mt
                    new = gz_load_env()
                    if mt is not None:
                        import json
                        with open(GZ_JSON, encoding="utf-8-sig") as f:
                            for kk, vv in json.load(f).items():
                                if kk in GZ_DEFAULT:
                                    new[kk] = type(GZ_DEFAULT[kk])(float(vv))
                    gz["cfg"] = new
                    diff = {kk: vv for kk, vv in new.items() if vv != GZ_DEFAULT[kk]}
                    say("[engine] 眼神/像不像設定（只列跟預設不同的）：%s" % (diff or "全部預設＝原本行為"))
            except Exception:
                log_exc("讀 gaze 設定（沿用上一份）", every=30)
        return gz["cfg"]

    def gz_face_w():
        """pitch_offset 的漸入漸出：有臉 0.5 秒升到 1，沒臉 0.5 秒降到 0（沒人時＝原畫姿勢）"""
        now = mono()
        dt = 0.0 if gz["t_w"] is None else min(0.2, now - gz["t_w"])
        gz["t_w"] = now
        tgt = 1.0 if S.get("face_on") else 0.0
        step = dt / 0.5
        gz["w"] = min(tgt, gz["w"] + step) if tgt > gz["w"] else max(tgt, gz["w"] - step)
        return gz["w"]

    def gz_null(kind, ratio, source_lmk, x_s, nk):
        """原畫自己的張眼/嘴型丟進 retarget 的結果（每張照片算一次，快取）"""
        key = (kind, id(S["src_info"]), round(float(ratio), 5))
        v = gz["null"].get(key)
        if v is None:
            if len(gz["null"]) > 8:
                gz["null"].clear()   # 換照片時舊的丟掉（不漏記憶體）
            if kind == "eye":
                r_in = pipe.calc_combined_eye_ratio([[ratio]], source_lmk)
                v = pipe.retarget_eye(x_s, r_in.astype(np.float32)).reshape(-1, nk, 3)
            else:
                r_in = pipe.calc_combined_lip_ratio([[ratio]], source_lmk)
                v = pipe.retarget_lip(x_s, r_in.astype(np.float32)).reshape(-1, nk, 3)
            v = np.array(v, np.float32)
            gz["null"][key] = v
        return v

    def gz_exp(de, G, dp):
        """表情差值 (1,21,3)：分區倍率 → 上限 → 眼神鎖定 → 眼球偏移（AdvancedLivePortrait calc_fe 的 pupil 公式）"""
        if G["exp_gain"] != 1.0 or G["exp_other_gain"] != 1.0 or G["exp_brow_gain"] != 1.0 or G["exp_mouth_gain"] != 1.0:
            g = np.ones((1, 21, 1), np.float64) * G["exp_gain"]
            g[:, GZ_OTHER] *= G["exp_other_gain"]
            g[:, GZ_BROW] *= G["exp_brow_gain"]
            g[:, GZ_MOUTH] *= G["exp_mouth_gain"]
            de = de * g
        lim = G["exp_limit"]
        if lim < 0.5:
            de = np.clip(de, -lim, lim)
        if G["gaze_lock"]:
            de = de.copy()
            de[:, GZ_EYE] = 0.0
        px = G["gaze_x"]
        py = G["gaze_y"] + G["gaze_pitch_comp"] * max(0.0, dp)
        if px or py:
            de = de.copy()
            if px > 0:
                de[0, 11, 0] += px * 0.0007
                de[0, 15, 0] += px * 0.001
            else:
                de[0, 11, 0] += px * 0.001
                de[0, 15, 0] += px * 0.0007
            de[0, 11, 1] += py * -0.001
            de[0, 15, 1] += py * -0.001
            eyes = -py / 2.0   # ALP：pupil_y 同時帶動眼皮（eyes -= pupil_y/2）
            de[0, 11, 1] += eyes * -0.001
            de[0, 13, 1] += eyes * 0.0003
            de[0, 15, 1] += eyes * -0.001
            de[0, 16, 1] += eyes * 0.0003
            de[0, 1, 1] += eyes * -0.00025
            de[0, 2, 1] += eyes * 0.00025
        return de

    # ---------------- [HAIRNECK1219] 設定（JSON 熱更新）與歪頭支點 ----------------
    hn = {"cfg": dict(HN_DEFAULT), "t_chk": -9.0, "mtime": "init"}

    def hn_get():
        now = mono()
        if now - hn["t_chk"] > 1.0:
            hn["t_chk"] = now
            try:
                mt = os.path.getmtime(HN_JSON_PATH) if os.path.isfile(HN_JSON_PATH) else None
                if mt != hn["mtime"]:
                    hn["mtime"] = mt
                    hn["cfg"] = hn_load()[0]
                    c = hn["cfg"]
                    say("[engine] 頭髮脖子修正：%s" % (
                        ("開 roll_max %.0f roll_pivot %g x %g hair_keep %d neck_clamp %d bg_plate %s"
                         % (c["roll_max"], c["roll_pivot"], c["roll_pivot_amt"], c["hair_keep"], c["neck_clamp"],
                            c["bg_plate"] or "-")) if c["enable"] else "關（原本行為）"))
            except Exception:
                log_exc("讀 hairneck 設定（沿用上一份）", every=30)
        return hn["cfg"]

    def _roll_pivot_canonical(info):
        """[HAIRNECK1219 (B)] 支點＝原畫上「AI 貼回範圍底邊、臉中心正下方」那一點（bg.neck_bottom，Mona≈(310,432)）。
        原畫座標 → 裁切 512 像素（M 的反矩陣）→ LivePortrait 關鍵點座標 [-1,1] → 去掉來源姿勢/縮放/平移＝canonical。
        回傳 1x1x3（給 x_c @ R 用）；拿不到 bgsep 臉框就回 None（＝不補償）。"""
        fb = getattr(bg, "face_box", None)
        if fb is None or not getattr(bg, "ready", False):
            return None
        x_s_info, R_s, x_s, M = info[0], info[2], info[4], info[9]
        px, py = 0.5 * (fb[0] + fb[2]), float(bg.neck_bottom)
        Mn = M.detach().float().cpu().numpy() if hasattr(M, "detach") else np.asarray(M, np.float64)
        Mn = np.asarray(Mn, np.float64).reshape(-1, 3)
        if Mn.shape[0] == 2:
            Mn = np.vstack([Mn, [0, 0, 1]])
        q = np.linalg.inv(Mn) @ np.array([px, py, 1.0])          # 原畫 → 裁切像素（dsize 512）
        xn, yn = q[0] / 512.0 * 2.0 - 1.0, q[1] / 512.0 * 2.0 - 1.0
        xs = np.asarray(x_s, np.float64).reshape(1, -1, 3)
        p_s = np.array([[[xn, yn, float(xs[0, :, 2].mean())]]], np.float64)
        t_s = np.asarray(x_s_info["t"], np.float64).reshape(1, 1, 3)
        sc = float(np.ravel(x_s_info["scale"])[0])
        p_c = ((p_s - t_s) / sc) @ np.transpose(np.asarray(R_s, np.float64), (0, 2, 1))
        say("[engine] 歪頭支點 原畫(%.0f,%.0f) → kp(%.3f,%.3f)" % (px, py, xn, yn))
        return p_c

    # ---------------- 一格：用控制值變形 ----------------
    # [CW] 刪掉 --prof_gpu 細分計時（gprof/_gsync 共 ~15 行）；平均 ms 那行診斷保留
    def render(alpha=None):
        info = S["src_info"][0]
        x_s_info, source_lmk, R_s, f_s, x_s, x_c_s = info[0], info[1], info[2], info[3], info[4], info[5]
        mask_ori_float, M = info[8], info[9]
        a = lambda v: np.array([[v]], np.float64)
        G = gz_get()
        # [GAZE1219] 點頭：只改「相對基準」的差值（低頭/抬頭分開倍率＋低頭上限＋有人時偏移）；全預設＝C("pitch") 原值
        bp = C("bpitch")
        dp = C("pitch") - bp
        dp = dp * (G["pitch_down_gain"] if dp > 0 else G["pitch_up_gain"])   # 低頭＝差值為正（同 TD blink01 的寫法）
        dp = min(dp, G["pitch_down_max"])
        if G["pitch_offset"]:
            dp = dp + G["pitch_offset"] * gz_face_w()
        # [HAIRNECK1219 (B)] 歪頭軟上限：身體（原畫）不會跟著歪，AI 歪太多脖子一定被拉長。
        #   roll_eff = L*tanh(roll/L)，L=roll_max（預設 25）：10°→9.5°、20°→16.6°、38°→22.7°。關閉時＝C("roll") 原值。
        H = hn_get()
        roll_v = C("roll")
        if H["enable"] and H["roll_max"] > 0:
            roll_v = H["roll_max"] * math.tanh(roll_v / H["roll_max"])
        R_d = get_rotation_matrix(a(bp + dp), a(C("yaw")), a(roll_v))
        R_b = get_rotation_matrix(a(C("bpitch")), a(C("byaw")), a(C("broll")))
        R_new = (R_d @ np.transpose(R_b, (0, 2, 1))) @ R_s
        t_new = x_s_info["t"].copy().astype(np.float64)
        t_new[..., 0] += C("tx")
        t_new[..., 1] += C("ty")
        t_new[..., 2] = 0
        scale_new = x_s_info["scale"] * float(np.clip(C("scale", 1.0), 0.7, 1.4))
        # [HAIRNECK1219 (B)] 歪頭支點改在「脖子」而不是頭中心：LivePortrait 的旋轉繞關鍵點原點（≈頭中心），
        #   歪頭時下巴往反方向甩 → 下巴到肩膀（stitching 固定）之間的脖子被 warp 拉長。
        #   修法：只針對 roll 造成的位移補一個平移，讓脖子支點不動（頭頂會往側邊多移一點）。這是 3D 關鍵點平移，不是 2D 拉伸。
        if H["enable"] and H["roll_pivot"] > 0 and abs(roll_v) > 0.05:
            try:
                piv = S.get("roll_pivot_c")
                if piv is None:
                    piv = S["roll_pivot_c"] = _roll_pivot_canonical(info)
                if piv is not None:
                    R_d0 = get_rotation_matrix(a(bp + dp), a(C("yaw")), a(0.0))
                    R_nr = (R_d0 @ np.transpose(R_b, (0, 2, 1))) @ R_s
                    shift = scale_new * (piv @ R_nr - piv @ R_new)      # 1x1x3
                    amt = float(H["roll_pivot_amt"])
                    t_new[..., 0] += amt * float(shift[0, 0, 0])
                    t_new[..., 1] += amt * float(shift[0, 0, 1])
            except Exception:
                log_exc("歪頭支點", every=0)
        de = np.array([C(n) for n in EXP_NAMES], np.float64).reshape(1, 21, 3)
        de = gz_exp(de, G, dp)   # [GAZE1219] 分區倍率、眼神鎖定、眼球偏移（全預設＝原樣）
        delta_new = x_s_info["exp"] + de
        x_d = (scale_new * (x_c_s @ R_new + delta_new) + t_new).astype(np.float32)
        nk = x_s.shape[1]
        k = scale_new / x_s_info["scale"]
        lip, eye = C("lip", -1.0), C("eye", -1.0)
        add = 0
        if lip >= 0:
            if G["lip_null"] and abs(lip - S["src_lip"]) < 1e-4:
                pass   # [GAZE1219] 閉嘴＝原畫嘴型，不用算
            else:
                lip_in = pipe.calc_combined_lip_ratio([[lip]], source_lmk)
                d_lip = pipe.retarget_lip(x_s, lip_in.astype(np.float32)).reshape(-1, nk, 3)
                if G["lip_null"]:
                    d_lip = d_lip - gz_null("lip", S["src_lip"], source_lmk, x_s, nk)
                add = add + d_lip * k
        if eye >= 0:
            s_eye = S["src_eye"]
            dz = G["blink_deadzone"]
            if dz > 0 and s_eye > 1e-4:   # [GAZE1219] 眨眼死區：小幅「眼睛變小」不算閉眼
                b = 1.0 - eye / s_eye
                b = max(0.0, (b - dz) / max(1e-3, 1.0 - dz))
                eye = s_eye * (1.0 - b)
            if G["eye_null"] and abs(eye - s_eye) < 1e-4:
                pass   # [GAZE1219] 沒眨眼＝原畫眼睛，不用算（也省一次推論）
            else:
                eye_in = pipe.calc_combined_eye_ratio([[eye]], source_lmk)
                d_eye = pipe.retarget_eye(x_s, eye_in.astype(np.float32)).reshape(-1, nk, 3)
                if G["eye_null"]:
                    d_eye = d_eye - gz_null("eye", s_eye, source_lmk, x_s, nk)
                add = add + d_eye * k
        x_d = x_d + add
        x_d = pipe.stitching(x_s, x_d)
        dm = G["drive_mult"] if G["drive_mult"] >= 0 else ip.driving_multiplier
        x_d = x_s + (x_d - x_s) * dm
        out_crop = pipe.model_dict["warping_spade"].predict(f_s, x_s, x_d.astype(np.float32))
        I = S["I_gpu"]   # [審查] 快取的照片張量（paste_back_pytorch 不會原地修改它，已對照 FLP 原始碼）
        if I is None:
            I = torch.from_numpy(S["img_src"]).to(pipe.device).float()
        if args.roi_paste and mask_ori_float is not None and S["proi"] is not None and S["base_rgba"] is not None:
            # [審查] ROI 貼回：遮罩外 mask_ori=0 → 原本的結果就是原照片，所以只在遮罩外框內做
            #        warp＋混合，只把這塊下載回 CPU，再貼到快取的整張底圖上。數學上和整張做一樣。
            try:
                x0, y0, x1, y1 = S["proi"]
                Mr = M[:2, :].clone().float()
                Mr[0, 2] -= x0
                Mr[1, 2] -= y0
                crop = out_crop.permute(2, 0, 1).float()
                back = _transform_img_torch(crop, Mr, dsize=(x1 - x0, y1 - y0)).permute(1, 2, 0)
                mk = mask_ori_float[y0:y1, x0:x1]
                if mk.dim() == 2:
                    mk = mk[..., None]
                roi = torch.clip(mk * back + (1 - mk) * I[y0:y1, x0:x1, :3], 0, 255)
                roi_np = roi.to(dtype=torch.uint8).cpu().numpy()
                rgba = S["base_rgba"].copy()
                rgba[y0:y1, x0:x1, :3] = roi_np
                if alpha is not None:
                    rgba[..., 3] = alpha
                return rgba
            except Exception:
                log_exc("ROI 貼回（改回整張）", every=0)
                args.roi_paste = 0   # [審查] 出錯一次就永久退回原本做法，不影響展出
        if mask_ori_float is not None:
            I = paste_back_pytorch(out_crop, M, I, mask_ori_float)
        if alpha is not None:   # 在 GPU 上接成 RGBA（省一次 CPU 大陣列複製）
            I = torch.cat([I[..., :3], torch.from_numpy(alpha).to(pipe.device).float()[..., None]], dim=2)
        return I.to(dtype=torch.uint8).cpu().numpy()

    def alpha_of(out_org):
        if not S["seg"] or not getattr(bg, "ready", False):
            return S["alpha_full"]
        rx0, ry0, rx1, ry1 = bg.roi
        roi_rgb = np.ascontiguousarray(out_org[ry0:ry1, rx0:rx1, :3])
        m = bg._seg_frame(roi_rgb) * bg.hfade_s
        if hasattr(bg, "hair_key"):   # [HAIRNECK1219 (A)] 側髮帶：AI 畫成背景的地方讓給原畫頭髮（關閉時原樣回傳）
            m = bg.hair_key(m, roi_rgb)
        a = np.zeros(out_org.shape[:2], np.uint8)
        a[ry0:ry1, rx0:rx1] = (np.clip(cv2.resize(m, (rx1 - rx0, ry1 - ry0), interpolation=cv2.INTER_LINEAR), 0, 1) * 255).astype(np.uint8)
        return a

    # 遮罩在背景執行緒算（CPU），跟下一格的 GPU 變形同時進行；用「最新算好的」遮罩（約晚 1 格，TD 會羽化）
    # [審查] 原本的競爭：①worker 讀完 job 再寫 None，中間主迴圈放進來的新 job 會被蓋掉；
    #        ②換照片時主執行緒的 bg.prepare 會改 bg.roi / hfade_s / small_size，並用同一個 MediaPipe 物件，
    #          worker 同時在 _seg_frame → 遮罩錯位、陣列形狀錯誤，嚴重時 MediaPipe 當掉；
    #        ③舊照片（或 seg 關掉前）算的遮罩，只要解析度一樣就會被新照片拿去用。
    #        修法：job/alpha 都帶 seg_ver；取放 job 用鎖；算遮罩時拿 seg_lock。
    segq = {"job": None, "alpha": None, "ev": threading.Event(), "lk": threading.Lock()}

    def seg_worker():
        while True:
            segq["ev"].wait()
            with segq["lk"]:
                segq["ev"].clear()
                job = segq["job"]
                segq["job"] = None
            if job is None:
                continue
            out, ver = job
            try:
                with seg_lock:
                    if ver != S["seg_ver"]:
                        continue   # 照片已換 / seg 已切換 → 這個工作作廢
                    a = alpha_of(out)
                if ver == S["seg_ver"]:
                    segq["alpha"] = (ver, a)
            except Exception:
                log_exc("遮罩")
                segq["alpha"] = None   # [CW] 算失敗就不要一直沿用很多格以前的舊遮罩（頭動了遮罩沒跟上＝鬼影）；改用全白
    threading.Thread(target=seg_worker, daemon=True).start()

    def current_alpha():
        a = segq["alpha"]
        if not S["seg"] or a is None or a[0] != S["seg_ver"] or a[1].shape != S["alpha_full"].shape:
            return S["alpha_full"]
        return a[1]

    def submit_seg(out):
        if S["seg"]:
            with segq["lk"]:
                segq["job"] = (out, S["seg_ver"])
                segq["ev"].set()

    # ---------------- 指令 ----------------
    def handle(line):
        parts = line.strip().split(None, 1)
        if not parts:
            return True
        cmd, rest = parts[0].lower(), (parts[1].strip() if len(parts) > 1 else "")
        say(f"[engine] 指令：{line.strip()}")
        if cmd == "quit":
            return False
        if cmd == "reload":
            load_source(rest)
        elif cmd in ("recenter", "recalibrate"):
            recenter()
        elif cmd == "seg":
            S["seg"] = 0 if rest in ("0", "off", "false") else 1
            S["seg_ver"] += 1   # [審查] 切換後不要拿切換前算的舊遮罩
        elif cmd == "snap" and (not rest or S.get("last_out") is None):
            txt.send("error", "snap: no frame yet / no path", True)   # [審查] 原本會誤報成 unknown command
        elif cmd == "snap":
            # [審查] cv2.imwrite 在 Windows 不能寫中文路徑（會默默失敗）→ 用 imencode＋tofile；失敗回報給 TD
            path = rest.strip().strip('"')
            okk, enc = cv2.imencode(os.path.splitext(path)[1] or ".png",
                                    cv2.cvtColor(np.ascontiguousarray(S["last_out"][..., :3]), cv2.COLOR_RGB2BGR))
            if okk:
                enc.tofile(path)
            else:
                txt.send("error", f"snap failed: {path}"[:200], True)
        else:
            txt.send("error", f"unknown command: {line.strip()[:60]}", True)
        return True

    parent_pid = os.getppid()

    def parent_alive():
        if os.name != "nt" or not parent_pid:
            return True
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k32.OpenProcess(0x1000, False, parent_pid)
        if not h:
            # [審查] 原本打不開就當作 TD 死了；權限不足（5＝ACCESS_DENIED）其實代表程序還在，不能誤殺
            return ctypes.get_last_error() == 5
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return (not ok) or code.value == 259

    # ---------------- 攝影機檢查 ----------------
    camchk = {"prev": None, "move_t": None, "dark_t": None}

    def cam_check(frame, now):
        """[CW] 回傳 eng_cam：0 正常 1 凍住 2 全黑。
        凍住＝「抽樣的 14400 個像素和上一格完全一樣」連續 3 秒。真的攝影機一定有感光雜訊，
        就算觀眾完全不動、場地沒人，每格也會有幾千個像素差 1–2 級；只有 OBS 待機圖 / TD 重送同一張 / Spout 卡住
        這種「數位上一模一樣」的畫面才會是 0。原本「64x36 平均差 < 0.15」在雜訊小的鏡頭（自動降噪、燈光足）
        量起來只有 0.03–0.13 → 空場景或站著不動就會誤報（見審查結果.md 模擬表）。
        全黑＝亮度平均 < 6 連續 2 秒（原本 1 格就切換，在臨界值附近會一直跳、一直送錯誤）。"""
        g = frame[::8, ::8, 1]               # 只取綠色通道、每 8 格取 1（720p → 90x160），不轉色不縮放，<0.1 ms
        prev, camchk["prev"] = camchk["prev"], g.copy()
        if prev is None or prev.shape != g.shape or np.count_nonzero(cv2.absdiff(g, prev)) > 8:
            camchk["move_t"] = now
        if camchk["move_t"] is None:
            camchk["move_t"] = now
        if float(g.mean()) < 6:
            camchk["dark_t"] = camchk["dark_t"] or now
            if now - camchk["dark_t"] > 2.0:
                return 2.0
        else:
            camchk["dark_t"] = None
        return 1.0 if now - camchk["move_t"] > 3.0 else 0.0

    # ---------------- 主迴圈 ----------------
    say("[engine] 開始主迴圈")
    last_seq, n_ai, t_fps, n_fps = 0, 0, mono(), 0          # [審查] 主迴圈計時全部改 monotonic
    last_ctl_sig, t_watch, t_eng = None, mono(), 0.0
    face_on = False
    vlog = VisitorLog(os.path.join(TEMP_DIR, "visitor_log")) if args.visitor_log else None
    running = True
    hn_t = [mono()]   # [HAIRNECK1219]
    while running:
        now = mono()
        # 指令
        while True:
            try:
                data = ctrl.recv(4096)
            except (BlockingIOError, socket.timeout):
                break
            except OSError:
                break
            try:
                keep = handle(data.decode("utf-8", "ignore"))
            except Exception as e:   # [審查] 原本指令處理出錯（例如 snap 寫不進去）會讓整個引擎結束
                log_exc("指令", every=0)
                txt.send("error", f"command failed: {e}"[:200], True)
                keep = True
            if not keep:
                running = False
                break
        if not running:
            break
        # [HAIRNECK1219] 去背相關設定（或背景板圖檔）改了 → 重新載入目前照片（沒有 JSON 時指紋永遠是 "off"，不會觸發）
        if now - hn_t[0] > 2.0:
            hn_t[0] = now
            try:
                sig = hn_prep_sig(hn_load()[0])
                if sig != S.get("hn_sig_tried", "off") and S.get("src_path"):
                    say("[engine] 頭髮脖子去背設定改變 → 重新載入照片")
                    load_source(S["src_path"])
            except Exception:
                log_exc("hairneck 重新載入", every=30)
        if now - t_watch > 2.0:
            t_watch = now
            if not parent_alive():
                say("[engine] 上層程序（TD）不見了 → 結束")
                break
            # [審查] 第二道看門狗：引擎若是經由 launcher/cmd 啟動，父程序不是 TD，TD 關掉也偵測不到，
            #        引擎會一直佔著 GPU 和 7010 埠，下次開 TD 新引擎起不來。收過控制值之後，
            #        「控制值」和「攝影機畫面」都斷超過 td_timeout 秒 → 結束。
            if args.td_timeout > 0 and ctl_t[0] > 0 and now - ctl_t[0] > args.td_timeout \
                    and now - cam.latest()[2] > args.td_timeout:
                say(f"[engine] {args.td_timeout:.0f} 秒沒收到 TD 控制值也沒有攝影機畫面 → 視為 TD 已關，結束")
                break
        if S["src_info"] is None:
            eng["eng_state"] = STATE["waiting_photo"]
            if now - t_eng > 0.5:
                t_eng = now; osc.send(eng)
            time.sleep(0.05)
            continue

        frame, seq, t_last = cam.latest()
        new_frame = frame is not None and seq != last_seq
        t_run = time.perf_counter()
        if new_frame:
            last_seq = seq
            # [攝影機檢查] v1 的「攝影機不動就警告」。[CW] 判斷改成 cam_check()（像素完全相同才算凍住）
            try:
                cam_st = cam_check(frame, now)
                if cam_st != eng["eng_cam"]:
                    say("[engine] 攝影機檢查：" + {0.0: "正常", 1.0: "⚠ 畫面凍住（每格都一模一樣）", 2.0: "⚠ 全黑畫面"}[cam_st])
                    # [CW] 恢復正常時送 none（原本不送 → "camera frozen" 一直掛在 TD 的 Statusextra）
                    txt.send("error", "camera " + ("frozen" if cam_st == 1 else "black") if cam_st else "none", True)
                eng["eng_cam"] = cam_st
            except Exception:
                log_exc("攝影機檢查")
            _tx = time.perf_counter()
            try:
                raw = extract(frame, cam.rgb)   # [審查] SpoutCam 給 RGB
            except Exception as e:
                log_exc("萃取")   # [審查] 限速
                txt.send("error", f"extract failed: {e}")
                pipe.src_lmk_pre = None
                raw = None
            if raw is None:
                if face_on:
                    say("[engine] 找不到臉")
                    S["t_face_lost"] = now
                face_on = False
                osc.send({"r_face": 0.0})
                eng["eng_state"] = STATE["noface"]
            else:
                if not face_on:
                    say("[engine] 找到臉")
                    # [審查] 原本臉消失再出現時沿用「上一個人位置」的裁切框，框要好幾格才追上，
                    #        這幾格的角度/位移是歪的，而 TD 剛好在「消失 >2 秒後重新出現」那一刻抓基準 → 基準抓錯。
                    #        消失超過 face_reset 秒就重建裁切框，並用新框重新萃取這一格。
                    tl = S.get("t_face_lost")
                    if tl is not None and now - tl > args.face_reset and hr.box is not None:
                        recenter()
                        try:
                            raw = extract(frame, cam.rgb) or raw
                        except Exception:
                            log_exc("萃取")
                face_on = True
                osc.send(raw)
                S["last_raw"] = raw
                eng["eng_state"] = STATE["running"]
            S["ms_x"] = (time.perf_counter() - _tx) * 1000
        elif frame is None or now - t_last > 2.0:
            eng["eng_state"] = STATE["waiting_camera"]
            if face_on:
                # [審查] 原本攝影機斷掉時 face_on 還是 True、TD 的 r_face 停在 1 → 肖像凍在最後的表情。
                #        改成當作沒臉，TD 就會把肖像 Lag 回靜止。
                say("[engine] 攝影機沒畫面 → 當作沒臉")
                face_on = False
                S["t_face_lost"] = now
                osc.send({"r_face": 0.0})
        if vlog is not None:   # [觀眾紀錄] 沿用 face_on / t_face_lost，不另外偵測
            vlog.tick(now, raw if (new_frame and face_on) else None, face_on, S.get("t_face_lost"), S.get("src_name", ""))

        S["face_on"] = face_on   # [GAZE1219] 給 pitch_offset 漸入漸出用
        with ctl_lock:
            sig = tuple(round(v, 4) for v in ctl.values())
        # 有臉：每個新攝影機格只變形一次（用 TD 最新的控制值，約晚 1 格）
        # 沒臉：TD 會把控制值慢慢 Lag 回靜止 → 控制值有變才重畫，最多每秒 10 次（省 GPU）
        idle_redraw = (not face_on) and sig != last_ctl_sig and now - S.get("t_render", 0) > 0.1
        if (new_frame and face_on) or idle_redraw or S.get("last_out") is None:
            S["t_render"] = now
            last_ctl_sig = sig
            try:
                _t1 = time.perf_counter()
                rgba = render(current_alpha())
                out = rgba[..., :3]
                _t2 = time.perf_counter()
                submit_seg(out)
                _t3 = time.perf_counter()
                S["last_out"] = out
                spout_send(rgba)
                _t4 = time.perf_counter()
                pr = S.setdefault("prof", [])
                pr.append((S.get("ms_x", 0), (_t2 - _t1) * 1000, (_t3 - _t2) * 1000, (_t4 - _t3) * 1000))
                if len(pr) >= 50:
                    a = np.mean(np.array(pr), 0)
                    say("[engine] 平均 ms：萃取 %.0f  變形 %.0f  遮罩 %.0f  送出 %.0f" % tuple(a))
                    with ctl_lock:
                        _c = dict(ctl)
                    say("[engine] 診斷：TD 控制封包 %d 個、頻道 %d 個｜c_pitch %.1f(基準 %.1f) c_yaw %.1f(基準 %.1f) c_lip %.3f c_eye %.3f｜有臉 %s" % (
                        ctl_n[0], len(_c), _c.get('pitch', 0), _c.get('bpitch', 0), _c.get('yaw', 0), _c.get('byaw', 0),
                        _c.get('lip', -1), _c.get('eye', -1), face_on))
                    _r = S.get("last_raw") or {}
                    say("[engine] 診斷：AI 量到的原始值｜pitch %.1f yaw %.1f roll %.1f｜嘴 r_mouth %.4f｜眼 %.3f/%.3f｜眉 %.3f" % (
                        _r.get('r_pitch', 0), _r.get('r_yaw', 0), _r.get('r_roll', 0), _r.get('r_mouth', 0),
                        _r.get('r_eye_l', 0), _r.get('r_eye_r', 0), _r.get('r_brow', 0)))
                    pr.clear()
                n_ai += 1    # [審查] 只算成功的格（原本失敗也算，FPS 會虛高）
                n_fps += 1
                S["t_render_fail"] = None
            except Exception as e:
                log_exc("變形")   # [審查] 限速；而且 last_out 還是 None 時下一圈會立刻重試 → 稍等一下免得空轉
                txt.send("error", f"render failed: {e}")
                # [CW] 連續 30 秒每格都失敗（CUDA 錯誤、GPU 記憶體爛掉…）＝這個程序救不回來了。
                #      原本會永遠留著、肖像凍住、TD 看門狗看到「程序還活著」不會重啟。現在自己結束 → 看門狗 3 秒後重開。
                S["t_render_fail"] = S.get("t_render_fail") or now
                if now - S["t_render_fail"] > 30.0:
                    say("[engine] 連續 30 秒變形失敗 → 結束，讓 TD 看門狗重新啟動")
                    txt.send("status", "error", True)
                    time.sleep(0.2)
                    os._exit(3)
                time.sleep(0.05)
            eng["eng_ms"] = (time.perf_counter() - t_run) * 1000
            eng["eng_frame"] = n_ai
        else:
            time.sleep(0.004)

        if now - t_fps >= 1.0:
            eng["eng_fps"] = n_fps / (now - t_fps)
            n_fps, t_fps = 0, now
            txt.send("status", {v: k for k, v in STATE.items()}[eng["eng_state"]])
            txt.tick()   # [CW] 錯誤字 10 秒沒更新就清掉（不再一整天掛在投影畫面上）
        if now - t_eng > 0.1:
            t_eng = now
            osc.send(eng)
        if args.max_frames and n_ai >= args.max_frames:
            say(f"[engine] max_frames {args.max_frames} 到了")
            break

    say("[engine] 結束")
    if vlog is not None:
        vlog.flush()   # [觀眾紀錄] 結束時還在看的那位也記下來
    cam.alive = False
    try:
        if sender is not None:
            sender.releaseSender()
    except Exception:
        pass
    txt.send("status", "stopped", True)
    time.sleep(0.2)
    os._exit(0)


if __name__ == "__main__":
    main()
