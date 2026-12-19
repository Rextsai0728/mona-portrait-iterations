# -*- coding: utf-8 -*-
"""
lp_engine_rgbfix.py — 啟動 lp_engine.py，但先修 FasterLivePortrait 的紅藍對調 bug（不改 FLP 資料夾、不改 lp_engine.py）。

bug：C:/FasterLivePortrait/src/models/mediapipe_face_model.py 的 predict(img_bgr) 做了兩次 BGR2RGB（互相抵銷），
     所以 MediaPipe 實際收到的是 BGR（紅藍對調）。所有呼叫端（FLP pipeline 172/489/524、lp_engine 鏡頭 816、救援 detect）都傳 BGR。
修法：import hook — 當 src.models.mediapipe_face_model 被載入時，把 MediaPipeFaceModel.predict 換成「只轉一次 RGB」的版本。
     輸出格式（像素座標 [x*w, y*h]、list of ndarray）與原版完全相同。

用法：參數跟 lp_engine.py 一模一樣，例：
    C:/FasterLivePortrait/venv/python.exe lp_engine_rgbfix.py --src photo.jpg --cam td
"""
import importlib.abc
import importlib.machinery
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(HERE, 'lp_engine.py')
TARGET = 'src.models.mediapipe_face_model'


def _patch(mod):
    import cv2
    import numpy as np

    def predict(self, *data):
        img_bgr = data[0]
        h, w = img_bgr.shape[:2]
        results = self.face_mesh.process(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))   # 只轉一次 → MediaPipe 收到 RGB
        if not results.multi_face_landmarks:
            return []
        outs = []
        for face_landmarks in results.multi_face_landmarks:
            outs.append(np.array([[lm.x * w, lm.y * h] for lm in face_landmarks.landmark]))
        return outs

    mod.MediaPipeFaceModel.predict = predict
    mod.MediaPipeFaceModel._rgbfix = True
    print('[rgbfix] MediaPipeFaceModel.predict 已改成餵 RGB', flush=True)


class _Loader(importlib.abc.Loader):
    def __init__(self, inner):
        self.inner = inner

    def create_module(self, spec):
        return self.inner.create_module(spec) if hasattr(self.inner, 'create_module') else None

    def exec_module(self, module):
        self.inner.exec_module(module)
        _patch(module)


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name != TARGET:
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is not None and spec.loader is not None:
            spec.loader = _Loader(spec.loader)
        return spec


if __name__ == '__main__':
    sys.meta_path.insert(0, _Finder())
    sys.argv[0] = ENGINE
    runpy.run_path(ENGINE, run_name='__main__')
