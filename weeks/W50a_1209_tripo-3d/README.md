# W50 12/09–12/10｜3D 路線：Tripo 建模＋綁骨＋原畫投影

[← 回總表](../../)

**做法**：用 Tripo AI 從正面圖生成蒙娜麗莎上半身 3D 模型 → Blender 修後腦、綁骨架、把原畫投影上去轉頭 45°。

**結果**：備案 — 轉頭時側面貼圖拉條紋、臉變糊；品質不到展覽標準，而且要預渲染、不能即時跟臉。

## 細節

- 步驟：Tripo GLB（69k 頂點，要先 weld 成 43k 才能平滑）→ 修後腦/腰背 → 21 骨骼自動權重 → 相機投影原畫 → 轉頭 45° 檢查。
- 圖：`tripo_4view.jpg`（白模四視角）、`rig_check.jpg`（骨架姿勢）、`turn45_projection.jpg`（投影後轉頭）；短片 `blender_3d_slice_1210.mp4`（3D 模型在畫框裡動的預覽）。
- .blend 檔每個約 17–18 MB 且依賴大貼圖，所以沒放進 repo。

**學到**：單張正面圖投影到 3D，側面一定沒資訊 → 需要多視角參考圖。

## 影像紀錄

<video src="blender_3d_slice_1210.mp4" controls muted loop playsinline width="480"></video>

`blender_3d_slice_1210.mp4` 12/10 Blender 3D 模型在畫框內的動作預覽。

![rig_check.jpg](rig_check.jpg)

![tripo_4view.jpg](tripo_4view.jpg)

![turn45_projection.jpg](turn45_projection.jpg)


### 英文詳細紀錄：[2026-12-09_v12-tripo-3d-model](../../versions/2026-12-09_v12-tripo-3d-model/notes.md)

<video src="../../versions/2026-12-09_v12-tripo-3d-model/blender_idle_slice.mp4" controls muted loop playsinline width="400"></video>

`blender_idle_slice.mp4`


> 隱私：所有畫面只保留蒙娜麗莎輸出，驅動者（真人）畫面一律裁掉。
