/**
 * 駭客任務文字人像（OpenProcessing, p5.js 1.x + ml5.js 1.x）
 *
 * 整個人由流動的數位雨文字組成，沒有任何描邊線：
 *   ① 人像遮罩（ml5 bodySegmentation）：只有人的範圍有字。
 *   ② 輪廓凸顯：每個字到遮罩邊緣的距離 → 越靠邊緣字越亮、越白、越大，像背光的邊緣光；
 *      人外面再有一圈很淡的光暈。
 *   ③ 內部明暗：字依視訊亮度決定亮暗（額頭、臉頰亮，眼窩暗），所以五官讀得出來。
 *   ④ 流動：數位雨往下落；轉頭或移動時，光流會把文字往左右帶動，停下來再慢慢彈回。
 *   ⑤ 鏡片（ml5 faceMesh 的眼睛特徵點）：鏡片範圍內的字改成「同心圓環旋轉」，
 *      外圈字大、內圈字小，相鄰的環反向旋轉，中間有亮弧掃過。有沒有戴眼鏡都適用。
 *
 * 文字內容：西班牙文、日文、英文、程式語言（每一欄一種語言，直著寫出完整短句）。
 * boids 概念：相鄰欄位的雨速互相對齊（alignmentWeight）、雨頭一條接著一條出現（relay）。
 *
 * 操作：R = 重來｜S = 存圖。左下角會顯示模型載入狀態；showDebug 可看遮罩與鏡片位置。
 * 沒有攝影機（或模型載入失敗）時，會用一個會轉頭的假人像示範。
 */

OPC.title('Matrix Text Portrait')
OPC.slider('fontSize', 11, 7, 24, 1)
OPC.slider('fallSpeed', 12, 2, 40, 1)
OPC.slider('trailLength', 14, 4, 40, 1)
OPC.slider('relay', 0.6, 0, 1, 0.05)
OPC.slider('alignmentWeight', 0.7, 0, 1, 0.05)
OPC.slider('ghostLevel', 0.35, 0, 1, 0.05)
OPC.slider('bodyLevel', 0.3, 0, 1, 0.05)
OPC.slider('faceDetail', 1.0, 0.3, 2.5, 0.1)
OPC.slider('lumGamma', 1.4, 0.5, 3, 0.1)
OPC.slider('rimBoost', 1.0, 0, 2, 0.1)
OPC.slider('rimWidth', 2.5, 1, 8, 0.5)
OPC.slider('rimSize', 0.3, 0, 0.8, 0.05)
OPC.slider('haloAmount', 0.35, 0, 1, 0.05)
OPC.slider('lensScale', 1.9, 1, 3, 0.1)
OPC.slider('lensSpin', 0.8, 0, 3, 0.1)
OPC.slider('lensGlow', 0.95, 0, 1.5, 0.05)
OPC.slider('motionFollow', 1.0, 0, 4, 0.1)
OPC.slider('glitch', 0.08, 0, 0.5, 0.01)
OPC.slider('colorHue', 128, 0, 360, 1)
OPC.slider('fade', 0.45, 0.1, 1, 0.05)
OPC.slider('bloom', 0.4, 0, 1, 0.05)
OPC.toggle('useSpanish', true)
OPC.toggle('useJapanese', true)
OPC.toggle('useEnglish', true)
OPC.toggle('useCode', true)
OPC.toggle('useChinese', false)
OPC.toggle('mirrorKana', true)
OPC.toggle('invertMask', false)
OPC.toggle('showDebug', false)
OPC.button('resetButton', 'Reset')
OPC.collapse()

// ---------------------------------------------------------------------
// 文字內容
// ---------------------------------------------------------------------
const FONT = "'DotGothic16','Noto Sans JP','PingFang TC','Microsoft JhengHei',monospace"

const CORPUS = {
  ES: ['despierta neo', 'la matrix te tiene', 'sigue al conejo blanco', 'no hay cuchara',
       'libera tu mente', 'bienvenido al desierto de lo real', '¿qué es real?', 'hola mundo', 'el futuro es ahora'],
  EN: ['wake up, neo...', 'follow the white rabbit', 'there is no spoon', 'free your mind',
       'the matrix has you', 'what is real?', 'hello world', 'knock knock'],
  JA: ['ネオ目を覚ませ', 'ウサギを追え', 'マトリックス', '現実の砂漠へようこそ', 'こんにちは世界', '夢から覚めよ'],
  CODE: ['const neo = await wake();', 'for (let i=0;i<n;i++) {}', 'while (true) { follow(rabbit); }',
         'def free(mind): return mind', 'import numpy as np', 'int main(void){return 0;}',
         'SELECT * FROM reality;', 'fn main() { println!("hi"); }', 'func main() { wake() }',
         '<div id="matrix"></div>', 'main = putStrLn "hello"', 'public static void main',
         'print("hello, world")', 'if (red) { exit(); } else { stay(); }', '#include <stdio.h>',
         '$ git commit -m "free"', 'let rec loop n = loop (n+1)'],
  ZH: ['駭客任務', '歡迎來到真實世界', '跟著白兔', '醒來吧', '虛擬與現實'],
}
const POOLS = {
  ES: 'abcdefghijklmnopqrstuvwxyzáéíóúñ¿¡',
  EN: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
  JA: 'ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ',
  CODE: '{}[]()<>;:=+-*/%&|!?#$_\\"\'0123456789',
  ZH: '駭客任務數位虛擬矩陣夢醒雲流真實現',
}
const POOLARR = {}
for (const k in POOLS) POOLARR[k] = Array.from(POOLS[k])

function activeLangs() {
  const a = []
  if (useSpanish) a.push('ES')
  if (useJapanese) a.push('JA')
  if (useEnglish) a.push('EN')
  if (useCode) a.push('CODE')
  if (useChinese) a.push('ZH')
  if (!a.length) a.push('EN')
  return a
}

function h32(a, b, c) {
  let h = Math.imul(a | 0, 374761393) + Math.imul(b | 0, 668265263) + Math.imul(c | 0, 1013904223)
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  return (h ^ (h >>> 16)) >>> 0
}
function h01(a, b, c) { return h32(a, b, c) / 4294967296 }
function smoothRange(a, b, x) { const t = constrain((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t) }

function makeText(lang) {
  let s = random(CORPUS[lang])
  if (lang === 'JA' && random() < 0.4) {
    s = ''
    const n = floor(random(6, 14))
    for (let i = 0; i < n; i++) s += random(POOLARR.JA)
  }
  return Array.from(s + '  ')
}

// ---------------------------------------------------------------------
// 全域狀態
// ---------------------------------------------------------------------
let cam = null, DPR = 1
let layer, LC, bloomA, bloomAX, bloomB, bloomBX      // 文字層（含殘影）與兩層光暈
let scv, scx, smv, smx, mcv, mcx, dbgC, dbgX, dbgImg // 取樣用的小畫布
let GW = 100, GH = 60, cw = 10, chh = 12             // 字格：每格一個字，取樣格 = 字格
const BS = 8
let BW = 13, BH = 8
let RAWL, MRAW, LUM, LUMP, M, SH, RIM, HAL, DIN, DOUT, BIN, FLOW, DISP
let colLang = [], colText = [], colOff, colSeed, rawSpeed, rawPhase, colLenK
let colSp, colPh, colHd, colL
let langKey = '', lastFontSize = -1
let mode = 'demo'
let polAvg = 0, autoInv = false
let lenses = [null, null], lensAlpha = 0, lensTarget = 0
let ringText = {}
let bufX, bufY, bufA, bufT, bufM, bufG, bufN = 0

const ml = {
  state: '尚未載入', seg: null, face: null, segReady: false, faceReady: false,
  segStarted: false, faceStarted: false, segRes: null, faceRes: null,
  segNew: false, faceNew: false, segOK: false, faceFound: false,
}

// ---------------------------------------------------------------------
// 初始化
// ---------------------------------------------------------------------
function setup() {
  const lk = document.createElement('link')
  lk.rel = 'stylesheet'
  lk.href = 'https://fonts.googleapis.com/css2?family=DotGothic16&display=swap'
  document.head.appendChild(lk)
  if (document.fonts) document.fonts.load('16px DotGothic16', 'ｱ')

  createCanvas(windowWidth, windowHeight)
  pixelDensity(Math.min(2, displayDensity()))
  DPR = pixelDensity()
  cam = createCapture(VIDEO)
  cam.hide()
  initGrid()
  initML()
}

function windowResized() {
  resizeCanvas(windowWidth, windowHeight)
  initGrid()
}

function makeCanvas(w, h) {
  const c = document.createElement('canvas')
  c.width = Math.max(1, Math.floor(w)); c.height = Math.max(1, Math.floor(h))
  return c
}

function initGrid() {
  GW = Math.max(20, Math.floor(width / (fontSize * 0.9)))
  GH = Math.max(12, Math.floor(height / (fontSize * 1.1)))
  cw = width / GW; chh = height / GH
  lastFontSize = fontSize

  scv = makeCanvas(GW, GH); scx = scv.getContext('2d', { willReadFrequently: true })
  smv = makeCanvas(GW, GH); smx = smv.getContext('2d', { willReadFrequently: true })
  mcv = makeCanvas(2, 2); mcx = mcv.getContext('2d')
  dbgC = makeCanvas(GW * 2, GH); dbgX = dbgC.getContext('2d')
  dbgImg = dbgX.createImageData(GW * 2, GH)

  const n = GW * GH
  RAWL = new Float32Array(n); MRAW = new Float32Array(n)
  LUM = new Float32Array(n); LUMP = new Float32Array(n); M = new Float32Array(n)
  SH = new Float32Array(n); RIM = new Float32Array(n); HAL = new Float32Array(n)
  DIN = new Float32Array(n); DOUT = new Float32Array(n); BIN = new Uint8Array(n)
  BW = Math.ceil(GW / BS); BH = Math.ceil(GH / BS)
  FLOW = new Float32Array(BW * BH); DISP = new Float32Array(BW * BH)
  bufX = new Float32Array(n); bufY = new Float32Array(n); bufA = new Float32Array(n)
  bufT = new Uint8Array(n); bufM = new Uint8Array(n); bufG = new Array(n)

  // 文字層與光暈
  layer = makeCanvas(width * DPR, height * DPR)
  LC = layer.getContext('2d')
  LC.fillStyle = '#000'; LC.fillRect(0, 0, layer.width, layer.height)
  bloomA = makeCanvas(width / 4, height / 4); bloomAX = bloomA.getContext('2d')
  bloomB = makeCanvas(width / 12, height / 12); bloomBX = bloomB.getContext('2d')

  buildColumns()
}

function buildColumns() {
  const langs = activeLangs()
  langKey = langs.join()
  colLang = []; colText = []
  colOff = new Int32Array(GW); colSeed = new Int32Array(GW)
  rawSpeed = new Float32Array(GW); rawPhase = new Float32Array(GW); colLenK = new Float32Array(GW)
  colSp = new Float32Array(GW); colPh = new Float32Array(GW); colHd = new Float32Array(GW); colL = new Float32Array(GW)
  for (let c = 0; c < GW; c++) {
    const lang = random(langs)
    colLang.push(lang)
    colText.push(makeText(lang))
    colOff[c] = floor(random(1000))
    colSeed[c] = floor(random(1e6))
    rawSpeed[c] = random(0.6, 1.4)
    rawPhase[c] = random()
    colLenK[c] = random(0.6, 1.4)
  }
  ringText = {}
}

// ---------------------------------------------------------------------
// 模型（ml5 沒載入時會自己從 unpkg 載入）
// ---------------------------------------------------------------------
function initML() {
  const go = () => {
    try {
      ml.state = '載入模型中…'
      ml.seg = ml5.bodySegmentation('SelfieSegmentation', { maskType: 'person' }, () => { ml.segReady = true })
      ml.face = ml5.faceMesh({ maxFaces: 1, refineLandmarks: false, flipped: false }, () => { ml.faceReady = true })
    } catch (e) {
      ml.state = '模型錯誤：' + e.message
    }
  }
  if (typeof ml5 !== 'undefined') go()
  else {
    ml.state = '載入 ml5…'
    const s = document.createElement('script')
    s.src = 'https://unpkg.com/ml5@1/dist/ml5.min.js'
    s.onload = go
    s.onerror = () => { ml.state = 'ml5 載入失敗（請在 OpenProcessing 手動加入 ml5 1.x 函式庫）' }
    document.head.appendChild(s)
  }
}

function camReady() {
  return cam && cam.elt && cam.elt.readyState >= 2 && cam.elt.videoWidth > 0
}

function startModelsIfReady() {
  if (!camReady()) return
  try {
    if (ml.segReady && !ml.segStarted) {
      ml.segStarted = true
      ml.seg.detectStart(cam, res => { if (res) { ml.segRes = res; ml.segNew = true; ml.segOK = true } })
    }
    if (ml.faceReady && !ml.faceStarted) {
      ml.faceStarted = true
      ml.face.detectStart(cam, res => { ml.faceRes = res; ml.faceNew = true; ml.faceFound = !!(res && res.length) })
    }
    if (ml.segStarted && ml.faceStarted) ml.state = '模型已啟動'
  } catch (e) {
    ml.state = '啟動錯誤：' + e.message
  }
}

// 取景方式：視訊以「cover」填滿畫布（裁掉多的部分），再左右鏡像
function cropFrac() {
  const ca = width / height
  const va = camReady() ? cam.elt.videoWidth / cam.elt.videoHeight : ca
  if (va > ca) { const fw = ca / va; return { fx: (1 - fw) / 2, fy: 0, fw, fh: 1 } }
  const fh = va / ca
  return { fx: 0, fy: (1 - fh) / 2, fw: 1, fh }
}

function sampleVideo() {
  const cr = cropFrac(), vw = cam.elt.videoWidth, vh = cam.elt.videoHeight
  scx.save()
  scx.translate(GW, 0); scx.scale(-1, 1)
  scx.drawImage(cam.elt, cr.fx * vw, cr.fy * vh, cr.fw * vw, cr.fh * vh, 0, 0, GW, GH)
  scx.restore()
  const d = scx.getImageData(0, 0, GW, GH).data
  for (let i = 0, n = GW * GH; i < n; i++) {
    RAWL[i] = (0.299 * d[4 * i] + 0.587 * d[4 * i + 1] + 0.114 * d[4 * i + 2]) / 255
  }
}

// 把 ml5 給的遮罩縮到字格大小；遮罩可能用 alpha 或紅色通道表示「人」，這裡自動判斷
function processMask(res) {
  const id = res.maskImageData
  if (id && id.width) {
    if (mcv.width !== id.width || mcv.height !== id.height) { mcv.width = id.width; mcv.height = id.height }
    mcx.putImageData(id, 0, 0)
  } else if (res.mask && res.mask.canvas) {
    mcv.width = res.mask.canvas.width; mcv.height = res.mask.canvas.height
    mcx.clearRect(0, 0, mcv.width, mcv.height)
    mcx.drawImage(res.mask.canvas, 0, 0)
  } else return
  const cr = cropFrac()
  smx.clearRect(0, 0, GW, GH)
  smx.save()
  smx.translate(GW, 0); smx.scale(-1, 1)
  smx.drawImage(mcv, cr.fx * mcv.width, cr.fy * mcv.height, cr.fw * mcv.width, cr.fh * mcv.height, 0, 0, GW, GH)
  smx.restore()
  const d = smx.getImageData(0, 0, GW, GH).data
  let amin = 255, amax = 0
  for (let i = 3, n = d.length; i < n; i += 4) { if (d[i] < amin) amin = d[i]; if (d[i] > amax) amax = d[i] }
  const useA = (amax - amin) > 100
  for (let i = 0, n = GW * GH; i < n; i++) MRAW[i] = (useA ? d[4 * i + 3] : d[4 * i]) / 255

  // 自動判斷極性：人通常在畫面中間。中間比邊緣暗 → 遮罩是反的
  let cs = 0, cn = 0, bs = 0, bn = 0
  for (let y = 0; y < GH; y++) {
    for (let x = 0; x < GW; x++) {
      const v = MRAW[y * GW + x], u = x / GW, w = y / GH
      if (u > 0.3 && u < 0.7 && w > 0.3 && w < 0.8) { cs += v; cn++ }
      else if (u < 0.1 || u > 0.9) { bs += v; bn++ }
    }
  }
  if (cn && bn) polAvg += ((cs / cn - bs / bn) - polAvg) * 0.2
  if (polAvg < -0.1) autoInv = true
  else if (polAvg > 0.1) autoInv = false
}

// 兩顆眼睛的特徵點 → 鏡片橢圓（畫布座標）
function updateLensesFromFace() {
  const f = ml.faceRes && ml.faceRes[0]
  if (!f || !f.keypoints || f.keypoints.length < 400 || !camReady()) { lensTarget = 0; return }
  const kp = f.keypoints
  const fw = cam.width || cam.elt.videoWidth, fh = cam.height || cam.elt.videoHeight
  const cr = cropFrac()
  const P = i => ({
    x: (1 - ((kp[i].x / fw - cr.fx) / cr.fw)) * width,     // 同樣左右鏡像
    y: ((kp[i].y / fh - cr.fy) / cr.fh) * height,
  })
  const eye = (a, b, t, u) => {
    const A = P(a), B = P(b), T = P(t), U = P(u)
    return { x: (A.x + B.x + T.x + U.x) / 4, y: (A.y + B.y + T.y + U.y) / 4, w: Math.hypot(A.x - B.x, A.y - B.y) }
  }
  const e1 = eye(33, 133, 159, 145), e2 = eye(263, 362, 386, 374)
  const L = e1.x < e2.x ? e1 : e2, R = e1.x < e2.x ? e2 : e1
  const roll = Math.atan2(R.y - L.y, R.x - L.x)
  setLensTarget(0, L, roll)
  setLensTarget(1, R, roll)
  lensTarget = 1
}

function setLensTarget(i, e, roll) {
  const rx = Math.max(6, e.w * 0.5 * lensScale)
  const tgt = { x: e.x, y: e.y, rx, ry: rx * 0.82, ang: roll }
  const cur = lenses[i]
  if (!cur) { lenses[i] = tgt; return }
  const k = 0.5
  cur.x += (tgt.x - cur.x) * k; cur.y += (tgt.y - cur.y) * k
  cur.rx += (tgt.rx - cur.rx) * k; cur.ry += (tgt.ry - cur.ry) * k
  cur.ang += (tgt.ang - cur.ang) * k
}

// 沒有攝影機時的示範：會轉頭的人像
function synth() {
  const t = frameCount * 0.012
  const sw = Math.sin(t * 1.1)
  const cx = 0.5 + 0.1 * sw, cy = 0.4, asp = width / height
  for (let y = 0; y < GH; y++) {
    for (let x = 0; x < GW; x++) {
      const u = x / GW, v = y / GH
      const dx = (u - cx) * asp, dy = v - cy
      const hr = Math.sqrt((dx / 0.17) ** 2 + (dy / 0.26) ** 2)
      const sx = (u - (0.5 + 0.06 * sw)) * asp, sy = v - 1.05
      const sr = Math.sqrt((sx / 0.55) ** 2 + (sy / 0.4) ** 2)
      const head = 1 - smoothRange(0.9, 1.05, hr)
      const body = 1 - smoothRange(0.9, 1.05, sr)
      let lum = 0.2 + 0.55 * head * (0.65 + 0.35 * (-dx / 0.17 - dy / 0.5)) + 0.25 * body * 0.6
      lum *= 1 - 0.6 * Math.exp(-(((dx - 0.07) ** 2 + (dy + 0.03) ** 2) / 0.0015))
      lum *= 1 - 0.6 * Math.exp(-(((dx + 0.07) ** 2 + (dy + 0.03) ** 2) / 0.0015))
      lum *= 1 - 0.5 * Math.exp(-((dx ** 2 / 0.004) + ((dy - 0.12) ** 2 / 0.0006)))
      const i = y * GW + x
      MRAW[i] = Math.max(head, body)
      RAWL[i] = constrain(lum, 0, 1)
    }
  }
  autoInv = false
  const ey = (cy - 0.03) * height, eo = 0.07 / asp * width
  const ex0 = (cx + 0.0) * width
  const rx = 0.05 * height
  lenses[0] = { x: ex0 - eo * 1.0, y: ey, rx, ry: rx * 0.82, ang: 0.12 * sw }
  lenses[1] = { x: ex0 + eo * 1.0, y: ey, rx, ry: rx * 0.82, ang: 0.12 * sw }
  lensTarget = 1
}

// ---------------------------------------------------------------------
// 每幀：輸入 → 遮罩、明暗、輪廓、光流
// ---------------------------------------------------------------------
function chamfer(D, B, target) {
  const W = GW, H = GH, BIG = 1000
  for (let i = 0; i < W * H; i++) D[i] = (B[i] === target) ? 0 : BIG
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const i = y * W + x
      let v = D[i]
      if (v === 0) continue
      if (x > 0) v = Math.min(v, D[i - 1] + 1)
      if (y > 0) {
        v = Math.min(v, D[i - W] + 1)
        if (x > 0) v = Math.min(v, D[i - W - 1] + 1.414)
        if (x < W - 1) v = Math.min(v, D[i - W + 1] + 1.414)
      }
      D[i] = v
    }
  }
  for (let y = H - 1; y >= 0; y--) {
    for (let x = W - 1; x >= 0; x--) {
      const i = y * W + x
      let v = D[i]
      if (v === 0) continue
      if (x < W - 1) v = Math.min(v, D[i + 1] + 1)
      if (y < H - 1) {
        v = Math.min(v, D[i + W] + 1)
        if (x < W - 1) v = Math.min(v, D[i + W + 1] + 1.414)
        if (x > 0) v = Math.min(v, D[i + W - 1] + 1.414)
      }
      D[i] = v
    }
  }
}

function updateInputs() {
  mode = !camReady() ? 'demo' : (ml.segOK ? 'full' : 'cam')
  if (mode === 'demo') {
    synth()
  } else {
    sampleVideo()
    if (ml.segNew) { ml.segNew = false; if (ml.segRes) processMask(ml.segRes) }
    if (mode === 'cam') MRAW.fill(1)                 // 模型還沒好：先整張畫面都變成字
    if (ml.faceNew) { ml.faceNew = false; updateLensesFromFace() }
    if (!ml.faceFound) lensTarget = 0
  }
  lensAlpha += (lensTarget - lensAlpha) * 0.15

  const n = GW * GH
  const inv = (autoInv !== invertMask) && mode === 'full'
  for (let i = 0; i < n; i++) {
    LUMP[i] = LUM[i]
    LUM[i] += (RAWL[i] - LUM[i]) * 0.55
    const tg = inv ? 1 - MRAW[i] : MRAW[i]
    M[i] += (tg - M[i]) * 0.45
    BIN[i] = M[i] > 0.5 ? 1 : 0
  }

  // 只用「人」的像素做自動曝光
  let sum = 0, cnt = 0
  for (let i = 0; i < n; i++) if (BIN[i]) { sum += LUM[i]; cnt++ }
  if (cnt < 30) { sum = 0; cnt = n; for (let i = 0; i < n; i++) sum += LUM[i] }
  const mean = sum / cnt
  let vs = 0
  for (let i = 0; i < n; i++) if (BIN[i] || cnt === n) vs += (LUM[i] - mean) * (LUM[i] - mean)
  const sd = Math.sqrt(vs / cnt)
  for (let i = 0; i < n; i++) {
    let v = constrain(0.5 + (LUM[i] - mean) / (sd + 0.03) * 0.28 * faceDetail, 0, 1)
    SH[i] = Math.pow(v, lumGamma)
  }

  // 輪廓：內側距離 → 邊緣光；外側距離 → 光暈
  chamfer(DIN, BIN, 0)
  chamfer(DOUT, BIN, 1)
  for (let i = 0; i < n; i++) {
    if (BIN[i]) { RIM[i] = Math.exp(-(DIN[i] - 1) / rimWidth); HAL[i] = 0 }
    else { RIM[i] = 0; HAL[i] = haloAmount * Math.exp(-(DOUT[i] - 1) / 1.8) }
  }

  // 水平光流（Lucas-Kanade，每 8×8 格一個值，單位 = 格/幀）→ 累積成位移，慢慢回彈
  const maxD = fontSize * 4
  for (let by = 0; by < BH; by++) {
    for (let bx = 0; bx < BW; bx++) {
      let sxt = 0, sxx = 0
      const y1 = Math.min(GH, (by + 1) * BS), x1 = Math.min(GW - 1, (bx + 1) * BS)
      for (let y = by * BS; y < y1; y++) {
        for (let x = Math.max(1, bx * BS); x < x1; x++) {
          const i = y * GW + x
          const ix = (LUM[i + 1] - LUM[i - 1]) * 0.5
          const it = LUM[i] - LUMP[i]
          sxt += ix * it; sxx += ix * ix
        }
      }
      const vx = constrain(-sxt / (sxx + 0.004), -3, 3)
      const conf = sxx / (sxx + 0.02)
      const b = by * BW + bx
      FLOW[b] += (vx * conf - FLOW[b]) * 0.35
      DISP[b] = constrain((DISP[b] + FLOW[b] * cw * motionFollow) * 0.9, -maxD, maxD)
    }
  }
}

function fieldCell(A, c, r) {
  const fx = constrain(c / BS - 0.5, 0, BW - 1), fy = constrain(r / BS - 0.5, 0, BH - 1)
  const x0 = fx | 0, y0 = fy | 0, x1 = Math.min(x0 + 1, BW - 1), y1 = Math.min(y0 + 1, BH - 1)
  const tx = fx - x0, ty = fy - y0
  const a = A[y0 * BW + x0], b = A[y0 * BW + x1], cc = A[y1 * BW + x0], d = A[y1 * BW + x1]
  return (a + (b - a) * tx) * (1 - ty) + (cc + (d - cc) * tx) * ty
}

// ---------------------------------------------------------------------
// 數位雨：每一欄一個「雨頭」，不用存任何字，全部用公式算
// ---------------------------------------------------------------------
function updateColumnParams(t) {
  for (let c = 0; c < GW; c++) {
    // 對齊：相鄰欄位的雨速互相靠近 → 整片同步下落的感覺
    let s = 0, n = 0
    for (let k = -3; k <= 3; k++) { const j = c + k; if (j >= 0 && j < GW) { s += rawSpeed[j]; n++ } }
    colSp[c] = rawSpeed[c] + (s / n - rawSpeed[c]) * alignmentWeight
    // 接力：relay 越高，相鄰欄位的雨頭相位越接近等差，變成一條接著一條掃過去
    const ph = relay * (c * 0.043) + (1 - relay) * rawPhase[c]
    colPh[c] = ph - Math.floor(ph)
    const L = trailLength * colLenK[c]
    colL[c] = L
    const cyc = GH + L + 6
    colHd[c] = (t * fallSpeed * colSp[c] + colPh[c] * cyc) % cyc
  }
}

function buildGlyphs(t) {
  updateColumnParams(t)
  bufN = 0
  const lensOn = lensAlpha > 0.05 && lenses[0] && lenses[1]
  const cs = [], sn = []
  if (lensOn) for (let k = 0; k < 2; k++) { cs.push(Math.cos(lenses[k].ang)); sn.push(Math.sin(lenses[k].ang)) }

  for (let r = 0; r < GH; r++) {
    const y = (r + 0.5) * chh
    for (let c = 0; c < GW; c++) {
      const i = r * GW + c
      const m = M[i]
      const rim = BIN[i] ? RIM[i] * rimBoost : 0
      const I = m * (bodyLevel + (1 - bodyLevel) * SH[i]) + rim * 0.8 * m + HAL[i] * (1 - m)
      if (I < 0.06) continue

      let x = (c + 0.5) * cw
      if (lensOn) {                                        // 鏡片內的格子交給同心圓環去畫
        let inside = false
        for (let k = 0; k < 2; k++) {
          const L = lenses[k]
          const dx = x - L.x, dy = y - L.y
          if (Math.abs(dx) > L.rx * 1.2 || Math.abs(dy) > L.rx * 1.2) continue
          const lx = dx * cs[k] + dy * sn[k], ly = -dx * sn[k] + dy * cs[k]
          if ((lx / L.rx) * (lx / L.rx) + (ly / L.ry) * (ly / L.ry) < 1.06) { inside = true; break }
        }
        if (inside) continue
      }

      const d = colHd[c] - r
      let a = 0, head = false
      if (d >= 0 && d < colL[c]) { a = Math.pow(1 - d / colL[c], 1.6); head = d < 1 }
      let rf = ghostLevel + (1 - ghostLevel) * a
      if (rim > 0) rf += (1 - rf) * Math.min(1, rim * 0.7)   // 邊緣不太受雨影響，輪廓才連續

      const text = colText[c], nn = text.length
      let gl = text[(r + colOff[c]) % nn]
      const tick = Math.floor(t * (head ? 10 : 1.5) + h01(colSeed[c], r, 3) * 7)
      const hh = h32(colSeed[c], r, tick)
      let al = I * rf
      const pool = POOLARR[colLang[c]]
      if ((hh & 1023) < (glitch + (a > 0.6 ? 0.12 : 0)) * 1024) gl = pool[(hh >>> 10) % pool.length]
      if (gl === ' ') { gl = pool[(hh >>> 10) % pool.length]; al *= 0.6 }   // 空格也補字，維持密度

      let tier = 0
      if (head && I > 0.15) { tier = 1; al = Math.min(1, I * 1.3) }
      else if (BIN[i] && RIM[i] > 0.4) tier = 2
      if (al < 0.03) continue

      x += fieldCell(DISP, c, r)                           // 光流位移：文字跟著動作左右流動
      bufX[bufN] = x; bufY[bufN] = y; bufA[bufN] = Math.min(1, al)
      bufT[bufN] = tier; bufG[bufN] = gl
      bufM[bufN] = (mirrorKana && colLang[c] === 'JA') ? 1 : 0
      bufN++
    }
  }
}

function drawGlyphs() {
  const tiers = [
    { font: fontSize, fill: 'hsl(' + colorHue + ',100%,58%)' },
    { font: fontSize, fill: 'hsl(' + colorHue + ',35%,93%)' },
    { font: fontSize * (1 + rimSize), fill: 'hsl(' + colorHue + ',75%,78%)' },
  ]
  for (let tr = 0; tr < 3; tr++) {
    LC.font = tiers[tr].font + 'px ' + FONT
    LC.fillStyle = tiers[tr].fill
    for (let k = 0; k < bufN; k++) {
      if (bufT[k] !== tr) continue
      LC.globalAlpha = bufA[k]
      if (bufM[k]) {                                       // 日文鏡像（像電影裡那樣）
        LC.setTransform(-DPR, 0, 0, DPR, bufX[k] * DPR, 0)
        LC.fillText(bufG[k], 0, bufY[k])
        LC.setTransform(DPR, 0, 0, DPR, 0, 0)
      } else {
        LC.fillText(bufG[k], bufX[k], bufY[k])
      }
    }
  }
  LC.globalAlpha = 1
}

// ---------------------------------------------------------------------
// 鏡片：同心圓環旋轉（外圈字大、內圈字小，相鄰環反向，亮弧掃過）
// ---------------------------------------------------------------------
function ringTextFor(li, k) {
  const key = li + '_' + k
  if (!ringText[key]) {
    const langs = activeLangs()
    const lang = langs[(li + k) % langs.length]
    ringText[key] = { lang, text: makeText(lang) }
  }
  return ringText[key]
}

function drawLenses(t) {
  if (lensAlpha < 0.03) return
  const TWO = Math.PI * 2
  for (let li = 0; li < 2; li++) {
    const L = lenses[li]
    if (!L) continue
    const K = constrain(Math.floor(L.rx / (fontSize * 1.15)), 3, 8)
    const ca = Math.cos(L.ang), sa = Math.sin(L.ang)
    for (let k = 0; k < K; k++) {
      const s = (k + 1) / K
      const fsz = fontSize * (0.75 + 1.1 * s)
      const dir = (k % 2 === 0) ? 1 : -1
      const a1 = L.rx * s, b1 = L.ry * s
      const circ = Math.PI * (3 * (a1 + b1) - Math.sqrt((3 * a1 + b1) * (a1 + 3 * b1)))   // 橢圓周長（Ramanujan）
      const n = Math.max(6, Math.floor(circ / (fsz * 0.95)))
      const spin = dir * t * lensSpin * (1.4 - 0.8 * s)                // 字隨環轉動
      const psi = dir * t * lensSpin * 2.2 * (1.1 - 0.5 * s)           // 亮弧轉得更快，字會流過亮弧
      const rt = ringTextFor(li, k), tx = rt.text, pool = POOLARR[rt.lang]
      LC.font = fsz + 'px ' + FONT
      for (let j = 0; j < n; j++) {
        const phi = spin + j * TWO / n
        let arc = (((psi - phi) * dir) % TWO + TWO) % TWO              // 在亮弧後面多遠（弧度）
        let a = 0, head = false
        if (arc < Math.PI * 0.9) { a = Math.pow(1 - arc / (Math.PI * 0.9), 1.5); head = arc < 0.12 }
        const ex = a1 * Math.cos(phi), ey = b1 * Math.sin(phi)
        const wx = L.x + ex * ca - ey * sa, wy = L.y + ex * sa + ey * ca
        const th = Math.atan2(L.ry * Math.cos(phi), -L.rx * Math.sin(phi)) + L.ang   // 切線方向，字頭朝外
        let gl = tx[j % tx.length]
        const tick = Math.floor(t * 2 + h01(li * 31 + k, j, 5) * 5)
        const hh = h32(li * 31 + k, j, tick)
        if ((hh & 1023) < (glitch + 0.05) * 1024 || gl === ' ') gl = pool[(hh >>> 10) % pool.length]
        LC.globalAlpha = Math.min(1, lensGlow * lensAlpha * (0.3 + 0.7 * a) * (0.7 + 0.3 * s))
        LC.fillStyle = head ? 'hsl(' + colorHue + ',35%,95%)' : 'hsl(' + colorHue + ',80%,' + (62 + 14 * a) + '%)'
        const co = Math.cos(th), si = Math.sin(th)
        LC.setTransform(DPR * co, DPR * si, -DPR * si, DPR * co, wx * DPR, wy * DPR)
        LC.fillText(gl, 0, 0)
      }
    }
    LC.setTransform(DPR, 0, 0, DPR, 0, 0)
  }
  LC.globalAlpha = 1
}

// ---------------------------------------------------------------------
// 繪圖
// ---------------------------------------------------------------------
function draw() {
  if (fontSize !== lastFontSize) initGrid()
  else if (langKey !== activeLangs().join()) buildColumns()
  startModelsIfReady()
  updateInputs()

  const t = frameCount / 60
  LC.setTransform(DPR, 0, 0, DPR, 0, 0)
  LC.globalAlpha = 1
  LC.fillStyle = 'rgba(0,4,2,' + fade + ')'               // 半透明黑：螢光殘影
  LC.fillRect(0, 0, width, height)
  LC.textAlign = 'center'
  LC.textBaseline = 'middle'
  buildGlyphs(t)
  drawGlyphs()
  drawLenses(t)

  const ctx = drawingContext
  ctx.save()
  ctx.globalAlpha = 1
  ctx.fillStyle = '#000'
  ctx.fillRect(0, 0, width, height)
  ctx.drawImage(layer, 0, 0, width, height)
  if (bloom > 0.01) {                                      // 光暈：縮小再放大 = 便宜的模糊
    bloomAX.clearRect(0, 0, bloomA.width, bloomA.height)
    bloomAX.drawImage(layer, 0, 0, bloomA.width, bloomA.height)
    bloomBX.clearRect(0, 0, bloomB.width, bloomB.height)
    bloomBX.drawImage(layer, 0, 0, bloomB.width, bloomB.height)
    ctx.globalCompositeOperation = 'lighter'
    ctx.globalAlpha = bloom
    ctx.drawImage(bloomA, 0, 0, width, height)
    ctx.globalAlpha = bloom * 0.8
    ctx.drawImage(bloomB, 0, 0, width, height)
  }
  ctx.restore()

  drawStatus()
  if (showDebug) drawDebug()
}

function drawStatus() {
  const ctx = drawingContext
  const msg = mode === 'demo' ? '示範模式（沒有攝影機）｜' + ml.state
    : mode === 'cam' ? '攝影機已開｜' + ml.state
    : ''
  if (!msg) return
  ctx.save()
  ctx.globalAlpha = 0.8
  ctx.fillStyle = 'hsl(' + colorHue + ',100%,70%)'
  ctx.font = '12px monospace'
  ctx.textAlign = 'left'
  ctx.textBaseline = 'alphabetic'
  ctx.fillText(msg, 12, height - 14)
  ctx.restore()
}

function drawDebug() {
  const d = dbgImg.data
  const n = GW * GH
  for (let y = 0; y < GH; y++) {
    for (let x = 0; x < GW; x++) {
      const i = y * GW + x
      const a = 4 * (y * GW * 2 + x), b = a + 4 * GW
      d[a] = 0; d[a + 1] = M[i] * 255; d[a + 2] = 0; d[a + 3] = 255                  // 左：遮罩
      d[b] = RIM[i] * 255; d[b + 1] = SH[i] * 255; d[b + 2] = 0; d[b + 3] = 255      // 右：明暗（綠）＋邊緣（紅）
    }
  }
  dbgX.putImageData(dbgImg, 0, 0)
  const ctx = drawingContext
  ctx.save()
  ctx.globalAlpha = 1
  ctx.drawImage(dbgC, 10, 10, 320, 160 * GH / GW * 2 / 2 * (GW / GW))
  ctx.strokeStyle = 'rgba(255,255,0,0.9)'
  ctx.lineWidth = 1
  if (lensAlpha > 0.05) for (const L of lenses) {
    if (!L) continue
    ctx.beginPath()
    ctx.ellipse(L.x, L.y, L.rx, L.ry, L.ang, 0, Math.PI * 2)
    ctx.stroke()
  }
  ctx.fillStyle = '#fff'
  ctx.font = '12px monospace'
  ctx.textAlign = 'left'
  ctx.textBaseline = 'alphabetic'
  ctx.fillText('mode ' + mode + '  seg ' + (ml.segOK ? 'ok' : '-') + '  face ' + (ml.faceFound ? 'yes' : 'no') +
    '  autoInv ' + autoInv + '  glyphs ' + bufN + '  fps ' + Math.round(frameRate()), 10, 10 + 160 * GH / GW + 16)
  ctx.fillText(ml.state, 10, 10 + 160 * GH / GW + 32)
  ctx.restore()
}

function buttonReleased(name) {
  if (name === 'resetButton') buildColumns()
}

function keyPressed() {
  if (key === 'r' || key === 'R') buildColumns()
  if (key === 's' || key === 'S') saveCanvas('matrix-text-portrait', 'png')
}
