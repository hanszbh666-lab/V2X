<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { CROSSWALK, JUNCTION_BOX, LANE_CENTERS, ROAD_BAND, SUMO_BOUNDARY } from '../utils/sumoCrossMap'

const props = defineProps({
  vehicles: { type: Array, default: () => [] },
  trafficLights: { type: Array, default: () => [] },
  showVehicles: { type: Boolean, default: true },
  showTrafficLights: { type: Boolean, default: true },
})

const canvasRef = ref(null)
const containerRef = ref(null)

let resizeObserver = null

const drawableVehicles = computed(() => (props.showVehicles ? props.vehicles : []))
const drawableLights = computed(() => (props.showTrafficLights ? props.trafficLights : []))

function toRadians(angle) {
  if (typeof angle !== 'number' || Number.isNaN(angle)) return 0
  // 兼容角度制/弧度制：绝对值大于 2π 视为角度制
  if (Math.abs(angle) > Math.PI * 2) return (angle * Math.PI) / 180
  return angle
}

function clamp01(n) {
  if (typeof n !== 'number' || Number.isNaN(n)) return 0
  return Math.min(1, Math.max(0, n))
}

function resizeCanvasToContainer() {
  const canvas = canvasRef.value
  const container = containerRef.value
  if (!canvas || !container) return

  const rect = container.getBoundingClientRect()
  const dpr = window.devicePixelRatio || 1
  const width = Math.max(1, Math.floor(rect.width))
  const height = Math.max(1, Math.floor(rect.height))

  canvas.width = Math.floor(width * dpr)
  canvas.height = Math.floor(height * dpr)
  canvas.style.width = `${width}px`
  canvas.style.height = `${height}px`

  const ctx = canvas.getContext('2d')
  if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
}

function draw() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const w = canvas.clientWidth
  const h = canvas.clientHeight

  const view = createViewTransform(w, h)

  drawIntersectionScene(ctx, w, h, view)

  drawTrafficLights(drawableLights.value, ctx, view)

  // ===== Placeholder API required by spec =====
  // drawVehicles(vehicles): accepts {x, y, angle, type}
  drawVehicles(drawableVehicles.value, ctx, view)
}

function createViewTransform(w, h) {
  const baseMinX = SUMO_BOUNDARY.minX
  const baseMaxX = SUMO_BOUNDARY.maxX
  const baseMinY = SUMO_BOUNDARY.minY
  const baseMaxY = SUMO_BOUNDARY.maxY
  const baseW = baseMaxX - baseMinX
  const baseH = baseMaxY - baseMinY

  let viewMinX = baseMinX
  let viewMaxX = baseMaxX
  let viewMinY = baseMinY
  let viewMaxY = baseMaxY

  const canvasAspect = w / Math.max(1, h)
  const worldAspect = baseW / baseH

  if (canvasAspect > worldAspect) {
    // Wider canvas: expand world in X to keep geometry proportions without letterboxing.
    const targetW = baseH * canvasAspect
    const delta = (targetW - baseW) / 2
    viewMinX = baseMinX - delta
    viewMaxX = baseMaxX + delta
  } else if (canvasAspect < worldAspect) {
    // Taller canvas: expand world in Y.
    const targetH = baseW / canvasAspect
    const delta = (targetH - baseH) / 2
    viewMinY = baseMinY - delta
    viewMaxY = baseMaxY + delta
  }

  const viewW = viewMaxX - viewMinX
  const viewH = viewMaxY - viewMinY
  const scaleX = w / viewW
  const scaleY = h / viewH

  const toCanvas = (x, y) => ({
    x: (x - viewMinX) * scaleX,
    y: (viewMaxY - y) * scaleY,
  })

  const toCanvasFromNorm = (nx, ny) => {
    const x = baseMinX + clamp01(nx) * baseW
    const y = baseMinY + clamp01(ny) * baseH
    return toCanvas(x, y)
  }

  return { toCanvas, toCanvasFromNorm, viewMinX, viewMaxX, viewMinY, viewMaxY, scale: Math.min(scaleX, scaleY) }
}

function computeBoundariesFromCenters(centers) {
  const sorted = Array.from(new Set(centers)).sort((a, b) => a - b)
  if (sorted.length === 0) return []
  if (sorted.length === 1) return [sorted[0] - 1, sorted[0] + 1]

  const bounds = []
  bounds.push(sorted[0] - (sorted[1] - sorted[0]) / 2)
  for (let i = 0; i < sorted.length - 1; i++) {
    bounds.push((sorted[i] + sorted[i + 1]) / 2)
  }
  bounds.push(sorted[sorted.length - 1] + (sorted[sorted.length - 1] - sorted[sorted.length - 2]) / 2)
  return bounds
}

function drawLaneMarkings(ctx, view) {
  const { toCanvas, viewMinX, viewMaxX, viewMinY, viewMaxY } = view

  const laneLine = 'rgba(255,255,255,0.12)'
  const edgeLine = 'rgba(255,255,255,0.16)'
  const centerLine = 'rgba(255,255,255,0.18)'

  const verticalCenters = [...LANE_CENTERS.n2c_x, ...LANE_CENTERS.s2c_x]
  const horizontalCenters = [...LANE_CENTERS.w2c_y, ...LANE_CENTERS.e2c_y]
  const xBounds = computeBoundariesFromCenters(verticalCenters)
  const yBounds = computeBoundariesFromCenters(horizontalCenters)

  const segsV = [
    [viewMinY, JUNCTION_BOX.min],
    [JUNCTION_BOX.max, viewMaxY],
  ]
  const segsH = [
    [viewMinX, JUNCTION_BOX.min],
    [JUNCTION_BOX.max, viewMaxX],
  ]

  // Vertical road markings (lines parallel to Y)
  for (let i = 0; i < xBounds.length; i++) {
    const x = xBounds[i]
    const isEdge = i === 0 || i === xBounds.length - 1
    const isCenter = Math.abs(x - 100) < 0.05

    ctx.strokeStyle = isEdge ? edgeLine : isCenter ? centerLine : laneLine
    ctx.lineWidth = isEdge || isCenter ? 1.5 : 1
    ctx.setLineDash(isEdge ? [] : [10, 10])

    for (const [y0, y1] of segsV) {
      const p0 = toCanvas(x, y0)
      const p1 = toCanvas(x, y1)
      ctx.beginPath()
      ctx.moveTo(p0.x, p0.y)
      ctx.lineTo(p1.x, p1.y)
      ctx.stroke()
    }
  }

  // Horizontal road markings (lines parallel to X)
  for (let i = 0; i < yBounds.length; i++) {
    const y = yBounds[i]
    const isEdge = i === 0 || i === yBounds.length - 1
    const isCenter = Math.abs(y - 100) < 0.05

    ctx.strokeStyle = isEdge ? edgeLine : isCenter ? centerLine : laneLine
    ctx.lineWidth = isEdge || isCenter ? 1.5 : 1
    ctx.setLineDash(isEdge ? [] : [10, 10])

    for (const [x0, x1] of segsH) {
      const p0 = toCanvas(x0, y)
      const p1 = toCanvas(x1, y)
      ctx.beginPath()
      ctx.moveTo(p0.x, p0.y)
      ctx.lineTo(p1.x, p1.y)
      ctx.stroke()
    }
  }

  ctx.setLineDash([])
}

function drawIntersectionScene(ctx, w, h, view) {
  ctx.clearRect(0, 0, w, h)
  ctx.fillStyle = '#070b14'
  ctx.fillRect(0, 0, w, h)

  const { toCanvas, viewMinX, viewMaxX, viewMinY, viewMaxY, scale } = view

  const roadColor = '#0b1220'
  const border = 'rgba(255,255,255,0.10)'
  const laneLine = 'rgba(255,255,255,0.12)'
  const stopLine = 'rgba(255,255,255,0.22)'

  // roads as bands (extend to view bounds so it visually fills the canvas)
  const left = toCanvas(viewMinX, ROAD_BAND.max)
  const right = toCanvas(viewMaxX, ROAD_BAND.min)
  ctx.fillStyle = roadColor
  ctx.fillRect(left.x, left.y, right.x - left.x, right.y - left.y)

  const bottom = toCanvas(ROAD_BAND.min, viewMinY)
  const top = toCanvas(ROAD_BAND.max, viewMaxY)
  ctx.fillRect(bottom.x, top.y, top.x - bottom.x, bottom.y - top.y)

  // junction box highlight
  const j0 = toCanvas(JUNCTION_BOX.min, JUNCTION_BOX.max)
  const j1 = toCanvas(JUNCTION_BOX.max, JUNCTION_BOX.min)
  ctx.fillStyle = 'rgba(255,255,255,0.03)'
  ctx.fillRect(j0.x, j0.y, j1.x - j0.x, j1.y - j0.y)

  // lane dashed center lines at axis
  const cx = toCanvas(100, 100).x
  const cy = toCanvas(100, 100).y
  ctx.strokeStyle = laneLine
  ctx.lineWidth = 1
  ctx.setLineDash([10, 10])
  ctx.beginPath()
  ctx.moveTo(toCanvas(viewMinX, 100).x, cy)
  ctx.lineTo(toCanvas(viewMaxX, 100).x, cy)
  ctx.moveTo(cx, toCanvas(100, viewMinY).y)
  ctx.lineTo(cx, toCanvas(100, viewMaxY).y)
  ctx.stroke()
  ctx.setLineDash([])

  // lane markings (8 lanes total + edges)
  drawLaneMarkings(ctx, view)

  // stop lines around junction boundary (using 86.4/113.6)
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
  // horizontal stop lines
  ctx.moveTo(sN0.x, sN0.y)
  ctx.lineTo(sN1.x, sN1.y)
  ctx.moveTo(sS0.x, sS0.y)
  ctx.lineTo(sS1.x, sS1.y)
  // vertical stop lines
  ctx.moveTo(sW0.x, sW0.y)
  ctx.lineTo(sW1.x, sW1.y)
  ctx.moveTo(sE0.x, sE0.y)
  ctx.lineTo(sE1.x, sE1.y)
  ctx.stroke()

  // zebra crosswalks
  drawCrosswalks(ctx, toCanvas, scale)

  // subtle vignette
  const size = Math.min(w, h)
  const g = ctx.createRadialGradient(cx, cy, size * 0.1, cx, cy, size * 0.85)
  g.addColorStop(0, 'rgba(0,0,0,0)')
  g.addColorStop(1, 'rgba(0,0,0,0.45)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, w, h)
}

function drawCrosswalks(ctx, toCanvas, scale) {
  // Use CROSSWALK bounds from net.xml (~88.4..111.6) and bandWidth ~4
  const stripe = Math.max(2, Math.floor(1.2 * scale))
  const gap = stripe

  const min = CROSSWALK.min
  const max = CROSSWALK.max
  const bw = CROSSWALK.bandWidth

  ctx.fillStyle = 'rgba(255,255,255,0.22)'

  // North crosswalk (horizontal stripes)
  const yN0 = toCanvas(0, max + bw).y
  const yN1 = toCanvas(0, max).y
  const xN0 = toCanvas(min, 0).x
  const xN1 = toCanvas(max, 0).x
  for (let x = xN0; x < xN1; x += stripe + gap) {
    ctx.fillRect(x, yN0, stripe, yN1 - yN0)
  }

  // South
  const yS0 = toCanvas(0, min).y
  const yS1 = toCanvas(0, min - bw).y
  for (let x = xN0; x < xN1; x += stripe + gap) {
    ctx.fillRect(x, yS0, stripe, yS1 - yS0)
  }

  // West (vertical stripes)
  const xW0 = toCanvas(min - bw, 0).x
  const xW1 = toCanvas(min, 0).x
  const yW0 = toCanvas(0, min).y
  const yW1 = toCanvas(0, max).y
  for (let y = yW1; y < yW0; y += stripe + gap) {
    ctx.fillRect(xW0, y, xW1 - xW0, stripe)
  }

  // East
  const xE0 = toCanvas(max, 0).x
  const xE1 = toCanvas(max + bw, 0).x
  for (let y = yW1; y < yW0; y += stripe + gap) {
    ctx.fillRect(xE0, y, xE1 - xE0, stripe)
  }
}

function signalColor(state) {
  const s = String(state ?? '').toUpperCase()
  if (s === 'G') return '#22c55e'
  if (s === 'Y') return '#eab308'
  return '#ef4444'
}

function laneSpan(centers) {
  const bounds = computeBoundariesFromCenters(centers)
  if (!bounds.length) return { min: 0, max: 0 }
  return { min: bounds[0], max: bounds[bounds.length - 1] }
}

function groupedPhaseStates(trafficLights) {
  // expected TL ids: TL-N/TL-S/TL-E/TL-W with state: R/Y/G
  let ns = 'R'
  let ew = 'R'
  for (const tl of trafficLights || []) {
    const id = String(tl.id ?? '').toUpperCase()
    const s = String(tl.state ?? '').toUpperCase()
    const state = s === 'G' || s === 'Y' || s === 'R' ? s : 'R'
    if (id.includes('N') || id.includes('S')) ns = state
    if (id.includes('E') || id.includes('W')) ew = state
  }
  return { ns, ew }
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

function drawPhaseBars(ctx, view, nsState, ewState) {
  const { toCanvas, scale } = view

  const barThickness = 1.9
  const offset = 0.9
  const outline = 'rgba(0,0,0,0.35)'

  const nSpan = laneSpan(LANE_CENTERS.n2c_x)
  const sSpan = laneSpan(LANE_CENTERS.s2c_x)
  const wSpan = laneSpan(LANE_CENTERS.w2c_y)
  const eSpan = laneSpan(LANE_CENTERS.e2c_y)

  const nsColor = signalColor(nsState)
  const ewColor = signalColor(ewState)

  // North (incoming n2c): horizontal bar just before junction
  fillWorldRect(
    ctx,
    toCanvas,
    nSpan.min,
    JUNCTION_BOX.max + offset - barThickness / 2,
    nSpan.max,
    JUNCTION_BOX.max + offset + barThickness / 2,
    nsColor
  )

  // South (incoming s2c)
  fillWorldRect(
    ctx,
    toCanvas,
    sSpan.min,
    JUNCTION_BOX.min - offset - barThickness / 2,
    sSpan.max,
    JUNCTION_BOX.min - offset + barThickness / 2,
    nsColor
  )

  // East (incoming e2c): vertical bar
  fillWorldRect(
    ctx,
    toCanvas,
    JUNCTION_BOX.max + offset - barThickness / 2,
    eSpan.min,
    JUNCTION_BOX.max + offset + barThickness / 2,
    eSpan.max,
    ewColor
  )

  // West (incoming w2c)
  fillWorldRect(
    ctx,
    toCanvas,
    JUNCTION_BOX.min - offset - barThickness / 2,
    wSpan.min,
    JUNCTION_BOX.min - offset + barThickness / 2,
    wSpan.max,
    ewColor
  )

  // outline for crispness
  ctx.strokeStyle = outline
  ctx.lineWidth = Math.max(1, Math.floor(scale * 0.02))
  const strokeRect = (x0, y0, x1, y1) => {
    const p0 = toCanvas(x0, y0)
    const p1 = toCanvas(x1, y1)
    const left = Math.min(p0.x, p1.x)
    const top = Math.min(p0.y, p1.y)
    const w = Math.abs(p1.x - p0.x)
    const h = Math.abs(p1.y - p0.y)
    ctx.strokeRect(left + 0.5, top + 0.5, Math.max(0, w - 1), Math.max(0, h - 1))
  }
  strokeRect(nSpan.min, JUNCTION_BOX.max + offset - barThickness / 2, nSpan.max, JUNCTION_BOX.max + offset + barThickness / 2)
  strokeRect(sSpan.min, JUNCTION_BOX.min - offset - barThickness / 2, sSpan.max, JUNCTION_BOX.min - offset + barThickness / 2)
  strokeRect(JUNCTION_BOX.max + offset - barThickness / 2, eSpan.min, JUNCTION_BOX.max + offset + barThickness / 2, eSpan.max)
  strokeRect(JUNCTION_BOX.min - offset - barThickness / 2, wSpan.min, JUNCTION_BOX.min - offset + barThickness / 2, wSpan.max)
}

function drawTrafficLights(trafficLights, ctx, view) {
  const { ns, ew } = groupedPhaseStates(trafficLights)
  drawPhaseBars(ctx, view, ns, ew)
}

function drawVehicles(vehicles, ctx, view) {
  const { toCanvasFromNorm } = view
  for (const v of vehicles) {
    const p = toCanvasFromNorm(v.x ?? 0, v.y ?? 0)
    const x = p.x
    const y = p.y
    const angle = toRadians(v.angle ?? 0)
    const type = String(v.type ?? 'car')

    const bodyColor = type === 'bus' ? 'rgba(251,146,60,0.95)' : 'rgba(56,189,248,0.95)'
    const outline = 'rgba(255,255,255,0.3)'

    // 车辆使用小圆点显示
    const radius = 2  // 圆点半径（像素）
    
    ctx.beginPath()
    ctx.arc(x, y, radius, 0, Math.PI * 2)
    
    ctx.fillStyle = bodyColor
    ctx.fill()

    ctx.strokeStyle = outline
    ctx.lineWidth = 1.5
    ctx.stroke()

    // Label (可选：显示车辆ID)
    // ctx.fillStyle = 'rgba(255,255,255,0.78)'
    // ctx.font = '10px system-ui, -apple-system, Segoe UI, Roboto, Arial'
    // ctx.fillText(String(v.id ?? ''), x + 6, y - 6)
  }
}

onMounted(() => {
  resizeCanvasToContainer()
  draw()

  resizeObserver = new ResizeObserver(() => {
    resizeCanvasToContainer()
    draw()
  })

  if (containerRef.value) resizeObserver.observe(containerRef.value)
})

onBeforeUnmount(() => {
  if (resizeObserver) resizeObserver.disconnect()
})

watch(
  () => [props.vehicles, props.trafficLights, props.showVehicles, props.showTrafficLights],
  () => draw(),
  { deep: true }
)
</script>

<template>
  <div ref="containerRef" class="h-full w-full">
    <canvas ref="canvasRef" class="h-full w-full" />
  </div>
</template>