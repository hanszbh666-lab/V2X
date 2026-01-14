<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { CROSSWALK, JUNCTION_BOX, LANE_CENTERS, ROAD_BAND, SUMO_BOUNDARY } from '../utils/sumoCrossMap'

const props = defineProps({
  enabled: { type: Boolean, default: true },
  trafficLight: {
    type: Object,
    default: () => ({ id: '', phase: 0, state_string: '' }),
  },
})

const containerRef = ref(null)
const canvasRef = ref(null)

let resizeObserver = null
let raf = null

function resizeCanvasToContainer() {
  const canvas = canvasRef.value
  const container = containerRef.value
  if (!canvas || !container) return

  const rect = container.getBoundingClientRect()
  const dpr = window.devicePixelRatio || 1
  const size = Math.max(1, Math.floor(Math.min(rect.width, rect.height)))

  canvas.width = Math.floor(size * dpr)
  canvas.height = Math.floor(size * dpr)
  canvas.style.width = `${size}px`
  canvas.style.height = `${size}px`

  const ctx = canvas.getContext('2d')
  if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
}

function colorForSignal(signal) {
  if (signal === 'G') return '#22c55e'
  if (signal === 'Y') return '#eab308'
  if (signal === 'R') return '#ef4444'
  return '#64748b'
}

function pickPhaseColors(stateString) {
  // SUMO信号灯状态字符串格式（30个字符）：
  // 字符0-5: 北向出口（n2c → c2w/c2s/c2e/c2n）
  // 字符6-11: 东向出口（e2c → c2n/c2w/c2s/c2e）
  // 字符12-17: 南向出口（s2c → c2e/c2n/c2w/c2s）
  // 字符18-23: 西向出口（w2c → c2s/c2e/c2n/c2w）
  // 字符24-27: 人行道（忽略）
  // 字符28-29: 额外信号（忽略）
  
  const s = String(stateString ?? '').toUpperCase()
  
  if (s.length < 24) {
    // 如果状态字符串太短，返回默认红灯
    return { nsSignal: 'R', ewSignal: 'R' }
  }
  
  // 南北方向（N→S 和 S→N 直行）：
  // 北向南直行: 字符1-3 (n2c → c2s)
  // 南向北直行: 字符13-15 (s2c → c2n)
  const nsChars = s[1] + s[2] + s[3] + s[13] + s[14] + s[15]
  
  // 东西方向（E→W 和 W→E 直行）：
  // 东向西直行: 字符7-9 (e2c → c2w)
  // 西向东直行: 字符19-21 (w2c → c2e)
  const ewChars = s[7] + s[8] + s[9] + s[19] + s[20] + s[21]
  
  // 判断主要信号（G优先，Y其次，否则R）
  const nsSignal = nsChars.includes('G') ? 'G' : nsChars.includes('Y') ? 'Y' : 'R'
  const ewSignal = ewChars.includes('G') ? 'G' : ewChars.includes('Y') ? 'Y' : 'R'
  
  return { nsSignal, ewSignal }
}

const phaseSignals = computed(() => pickPhaseColors(props.trafficLight?.state_string))

function computeBoundariesFromCenters(centers) {
  if (!Array.isArray(centers) || centers.length < 2) return []
  const sorted = [...centers].sort((a, b) => a - b)
  const bounds = [sorted[0] - (sorted[1] - sorted[0]) / 2]
  for (let i = 0; i < sorted.length - 1; i++) bounds.push((sorted[i] + sorted[i + 1]) / 2)
  bounds.push(sorted[sorted.length - 1] + (sorted[sorted.length - 1] - sorted[sorted.length - 2]) / 2)
  return bounds
}

function laneSpan(centers) {
  const bounds = computeBoundariesFromCenters(centers)
  if (!bounds.length) return { min: 0, max: 0 }
  return { min: bounds[0], max: bounds[bounds.length - 1] }
}

function createTransform(size) {
  const pad = 10
  const bounds = size - pad * 2
  const world = SUMO_BOUNDARY.maxX - SUMO_BOUNDARY.minX
  const scale = bounds / world
  const originX = (size - world * scale) / 2
  const originY = (size - world * scale) / 2
  const toCanvas = (x, y) => ({
    x: originX + (x - SUMO_BOUNDARY.minX) * scale,
    y: originY + (SUMO_BOUNDARY.maxY - y) * scale,
  })
  return { toCanvas, scale, originX, originY, world }
}

function fillWorldRect(ctx, toCanvas, x0, y0, x1, y1, color) {
  const p0 = toCanvas(x0, y0)
  const p1 = toCanvas(x1, y1)
  const left = Math.min(p0.x, p1.x)
  const top = Math.min(p0.y, p1.y)
  const w = Math.abs(p1.x - p0.x)
  const h = Math.abs(p1.y - p0.y)
  ctx.fillStyle = color
  ctx.fillRect(left, top, w, h)
}

function drawIntersection(ctx, size) {
  ctx.fillStyle = '#070b14'
  ctx.fillRect(0, 0, size, size)

  const { toCanvas, scale, originX, originY, world } = createTransform(size)

  const roadColor = '#0b1220'
  const laneLine = 'rgba(255,255,255,0.18)'
  const edgeLine = 'rgba(255,255,255,0.10)'
  const stopLine = 'rgba(255,255,255,0.22)'

  // roads as bands
  const left = toCanvas(SUMO_BOUNDARY.minX, ROAD_BAND.max)
  const right = toCanvas(SUMO_BOUNDARY.maxX, ROAD_BAND.min)
  ctx.fillStyle = roadColor
  ctx.fillRect(left.x, left.y, right.x - left.x, right.y - left.y)
  const bottom = toCanvas(ROAD_BAND.min, SUMO_BOUNDARY.minY)
  const top = toCanvas(ROAD_BAND.max, SUMO_BOUNDARY.maxY)
  ctx.fillRect(bottom.x, top.y, top.x - bottom.x, bottom.y - top.y)

  // junction box highlight
  const j0 = toCanvas(JUNCTION_BOX.min, JUNCTION_BOX.max)
  const j1 = toCanvas(JUNCTION_BOX.max, JUNCTION_BOX.min)
  ctx.fillStyle = 'rgba(255,255,255,0.03)'
  ctx.fillRect(j0.x, j0.y, j1.x - j0.x, j1.y - j0.y)

  // lane markings (simplified, consistent with main map geometry)
  const dash = (arr) => {
    try {
      ctx.setLineDash(arr)
    } catch {
      // ignore
    }
  }

  const drawLaneSet = ({ orientation, centers, band, junctionCut }) => {
    const bounds = computeBoundariesFromCenters(centers)
    if (bounds.length < 2) return

    // outer boundaries
    ctx.strokeStyle = 'rgba(255,255,255,0.35)'
    ctx.lineWidth = 2
    dash([])

    if (orientation === 'vertical') {
      const xL = bounds[0]
      const xR = bounds[bounds.length - 1]
      for (const x of [xL, xR]) {
        const a1 = toCanvas(x, band.min)
        const b1 = toCanvas(x, junctionCut.min)
        const a2 = toCanvas(x, junctionCut.max)
        const b2 = toCanvas(x, band.max)
        ctx.beginPath(); ctx.moveTo(a1.x, a1.y); ctx.lineTo(b1.x, b1.y); ctx.stroke()
        ctx.beginPath(); ctx.moveTo(a2.x, a2.y); ctx.lineTo(b2.x, b2.y); ctx.stroke()
      }

      ctx.strokeStyle = laneLine
      ctx.lineWidth = 1
      dash([6, 6])
      for (let i = 1; i < bounds.length - 1; i++) {
        const x = bounds[i]
        const a1 = toCanvas(x, band.min)
        const b1 = toCanvas(x, junctionCut.min)
        const a2 = toCanvas(x, junctionCut.max)
        const b2 = toCanvas(x, band.max)
        ctx.beginPath(); ctx.moveTo(a1.x, a1.y); ctx.lineTo(b1.x, b1.y); ctx.stroke()
        ctx.beginPath(); ctx.moveTo(a2.x, a2.y); ctx.lineTo(b2.x, b2.y); ctx.stroke()
      }
    } else {
      const yB = bounds[0]
      const yT = bounds[bounds.length - 1]
      for (const y of [yB, yT]) {
        const a1 = toCanvas(band.min, y)
        const b1 = toCanvas(junctionCut.min, y)
        const a2 = toCanvas(junctionCut.max, y)
        const b2 = toCanvas(band.max, y)
        ctx.beginPath(); ctx.moveTo(a1.x, a1.y); ctx.lineTo(b1.x, b1.y); ctx.stroke()
        ctx.beginPath(); ctx.moveTo(a2.x, a2.y); ctx.lineTo(b2.x, b2.y); ctx.stroke()
      }

      ctx.strokeStyle = laneLine
      ctx.lineWidth = 1
      dash([6, 6])
      for (let i = 1; i < bounds.length - 1; i++) {
        const y = bounds[i]
        const a1 = toCanvas(band.min, y)
        const b1 = toCanvas(junctionCut.min, y)
        const a2 = toCanvas(junctionCut.max, y)
        const b2 = toCanvas(band.max, y)
        ctx.beginPath(); ctx.moveTo(a1.x, a1.y); ctx.lineTo(b1.x, b1.y); ctx.stroke()
        ctx.beginPath(); ctx.moveTo(a2.x, a2.y); ctx.lineTo(b2.x, b2.y); ctx.stroke()
      }
    }
    dash([])
  }

  drawLaneSet({
    orientation: 'vertical',
    centers: [...LANE_CENTERS.n2c_x, ...LANE_CENTERS.s2c_x],
    band: { min: SUMO_BOUNDARY.minY, max: SUMO_BOUNDARY.maxY },
    junctionCut: { min: JUNCTION_BOX.min, max: JUNCTION_BOX.max },
  })
  drawLaneSet({
    orientation: 'horizontal',
    centers: [...LANE_CENTERS.e2c_y, ...LANE_CENTERS.w2c_y],
    band: { min: SUMO_BOUNDARY.minX, max: SUMO_BOUNDARY.maxX },
    junctionCut: { min: JUNCTION_BOX.min, max: JUNCTION_BOX.max },
  })

  // stop lines around junction boundary
  const sN0 = toCanvas(JUNCTION_BOX.min, JUNCTION_BOX.max)
  const sN1 = toCanvas(JUNCTION_BOX.max, JUNCTION_BOX.max)
  const sS0 = toCanvas(JUNCTION_BOX.min, JUNCTION_BOX.min)
  const sS1 = toCanvas(JUNCTION_BOX.max, JUNCTION_BOX.min)
  const sW0 = toCanvas(JUNCTION_BOX.min, JUNCTION_BOX.min)
  const sW1 = toCanvas(JUNCTION_BOX.min, JUNCTION_BOX.max)
  const sE0 = toCanvas(JUNCTION_BOX.max, JUNCTION_BOX.min)
  const sE1 = toCanvas(JUNCTION_BOX.max, JUNCTION_BOX.max)
  ctx.strokeStyle = stopLine
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(sN0.x, sN0.y)
  ctx.lineTo(sN1.x, sN1.y)
  ctx.moveTo(sS0.x, sS0.y)
  ctx.lineTo(sS1.x, sS1.y)
  ctx.moveTo(sW0.x, sW0.y)
  ctx.lineTo(sW1.x, sW1.y)
  ctx.moveTo(sE0.x, sE0.y)
  ctx.lineTo(sE1.x, sE1.y)
  ctx.stroke()

  // crosswalks - 绘制斑马线（4个方向）
  ctx.strokeStyle = 'rgba(255,255,255,0.18)'
  ctx.lineWidth = 2
  const cwMin = CROSSWALK.min
  const cwMax = CROSSWALK.max
  const cwBand = CROSSWALK.bandWidth
  
  // 北侧斑马线（横向）
  for (let x = cwMin; x <= cwMax; x += cwBand * 2) {
    const a = toCanvas(x, cwMax + 2)
    const b = toCanvas(x + cwBand, cwMax + 2)
    ctx.beginPath()
    ctx.moveTo(a.x, a.y)
    ctx.lineTo(b.x, b.y)
    ctx.stroke()
  }
  
  // 南侧斑马线（横向）
  for (let x = cwMin; x <= cwMax; x += cwBand * 2) {
    const a = toCanvas(x, cwMin - 2)
    const b = toCanvas(x + cwBand, cwMin - 2)
    ctx.beginPath()
    ctx.moveTo(a.x, a.y)
    ctx.lineTo(b.x, b.y)
    ctx.stroke()
  }
  
  // 西侧斑马线（纵向）
  for (let y = cwMin; y <= cwMax; y += cwBand * 2) {
    const a = toCanvas(cwMin - 2, y)
    const b = toCanvas(cwMin - 2, y + cwBand)
    ctx.beginPath()
    ctx.moveTo(a.x, a.y)
    ctx.lineTo(b.x, b.y)
    ctx.stroke()
  }
  
  // 东侧斑马线（纵向）
  for (let y = cwMin; y <= cwMax; y += cwBand * 2) {
    const a = toCanvas(cwMax + 2, y)
    const b = toCanvas(cwMax + 2, y + cwBand)
    ctx.beginPath()
    ctx.moveTo(a.x, a.y)
    ctx.lineTo(b.x, b.y)
    ctx.stroke()
  }

  // border
  ctx.strokeStyle = edgeLine
  ctx.lineWidth = 1
  ctx.strokeRect(originX + 0.5, originY + 0.5, world * scale - 1, world * scale - 1)
}

function drawSignals(ctx, size) {
  const enabled = !!props.enabled
  const { nsSignal, ewSignal } = phaseSignals.value
  const nsColor = enabled ? colorForSignal(nsSignal) : 'rgba(148,163,184,0.25)'
  const ewColor = enabled ? colorForSignal(ewSignal) : 'rgba(148,163,184,0.25)'

  const { toCanvas, scale } = createTransform(size)

  const barThickness = 1.9
  const offset = 0.9
  const outline = enabled ? 'rgba(0,0,0,0.35)' : 'rgba(0,0,0,0.18)'

  const nSpan = laneSpan(LANE_CENTERS.n2c_x)
  const sSpan = laneSpan(LANE_CENTERS.s2c_x)
  const wSpan = laneSpan(LANE_CENTERS.w2c_y)
  const eSpan = laneSpan(LANE_CENTERS.e2c_y)

  // north/south: horizontal bars just before the stop line; east/west: vertical bars
  fillWorldRect(
    ctx,
    toCanvas,
    nSpan.min,
    JUNCTION_BOX.max + offset - barThickness / 2,
    nSpan.max,
    JUNCTION_BOX.max + offset + barThickness / 2,
    nsColor
  )
  fillWorldRect(
    ctx,
    toCanvas,
    sSpan.min,
    JUNCTION_BOX.min - offset - barThickness / 2,
    sSpan.max,
    JUNCTION_BOX.min - offset + barThickness / 2,
    nsColor
  )
  fillWorldRect(
    ctx,
    toCanvas,
    JUNCTION_BOX.max + offset - barThickness / 2,
    eSpan.min,
    JUNCTION_BOX.max + offset + barThickness / 2,
    eSpan.max,
    ewColor
  )
  fillWorldRect(
    ctx,
    toCanvas,
    JUNCTION_BOX.min - offset - barThickness / 2,
    wSpan.min,
    JUNCTION_BOX.min - offset + barThickness / 2,
    wSpan.max,
    ewColor
  )

  // outline
  ctx.strokeStyle = outline
  ctx.lineWidth = Math.max(1, Math.floor(scale * 0.02))
  const strokeWorldRect = (x0, y0, x1, y1) => {
    const p0 = toCanvas(x0, y0)
    const p1 = toCanvas(x1, y1)
    const left = Math.min(p0.x, p1.x)
    const top = Math.min(p0.y, p1.y)
    const w = Math.abs(p1.x - p0.x)
    const h = Math.abs(p1.y - p0.y)
    ctx.strokeRect(left + 0.5, top + 0.5, Math.max(0, w - 1), Math.max(0, h - 1))
  }
  strokeWorldRect(nSpan.min, JUNCTION_BOX.max + offset - barThickness / 2, nSpan.max, JUNCTION_BOX.max + offset + barThickness / 2)
  strokeWorldRect(sSpan.min, JUNCTION_BOX.min - offset - barThickness / 2, sSpan.max, JUNCTION_BOX.min - offset + barThickness / 2)
  strokeWorldRect(JUNCTION_BOX.max + offset - barThickness / 2, eSpan.min, JUNCTION_BOX.max + offset + barThickness / 2, eSpan.max)
  strokeWorldRect(JUNCTION_BOX.min - offset - barThickness / 2, wSpan.min, JUNCTION_BOX.min - offset + barThickness / 2, wSpan.max)
}

function draw() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const size = canvas.clientWidth
  drawIntersection(ctx, size)
  drawSignals(ctx, size)
}

function scheduleDraw() {
  if (raf) cancelAnimationFrame(raf)
  raf = requestAnimationFrame(draw)
}

onMounted(() => {
  resizeCanvasToContainer()
  scheduleDraw()
  resizeObserver = new ResizeObserver(() => {
    resizeCanvasToContainer()
    scheduleDraw()
  })
  if (containerRef.value) resizeObserver.observe(containerRef.value)
})

onBeforeUnmount(() => {
  if (raf) cancelAnimationFrame(raf)
  if (resizeObserver) resizeObserver.disconnect()
})

watch(
  () => [props.enabled, props.trafficLight],
  () => scheduleDraw(),
  { deep: true }
)
</script>

<template>
  <div ref="containerRef" class="h-full w-full">
    <canvas ref="canvasRef" class="h-full w-full rounded-lg" />
  </div>
</template>
