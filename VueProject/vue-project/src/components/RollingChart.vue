<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  points: { type: Array, default: () => [] },
  enabled: { type: Boolean, default: true },
})

const canvasRef = ref(null)
const containerRef = ref(null)
let resizeObserver = null

const safePoints = computed(() => (Array.isArray(props.points) ? props.points : []))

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

function drawLine(ctx, xs, ys, color) {
  if (!xs.length) return
  ctx.strokeStyle = color
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(xs[0], ys[0])
  for (let i = 1; i < xs.length; i++) ctx.lineTo(xs[i], ys[i])
  ctx.stroke()
}

function draw() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const w = canvas.clientWidth
  const h = canvas.clientHeight
  ctx.clearRect(0, 0, w, h)

  // background
  ctx.fillStyle = '#070b14'
  ctx.fillRect(0, 0, w, h)

  // frame
  ctx.strokeStyle = 'rgba(255,255,255,0.10)'
  ctx.lineWidth = 1
  ctx.strokeRect(0.5, 0.5, w - 1, h - 1)

  // title & legend
  ctx.fillStyle = 'rgba(255,255,255,0.85)'
  ctx.font = '12px system-ui, -apple-system, Segoe UI, Roboto, Arial'
  ctx.fillText('Vehicle Count & Avg Speed (rolling)', 10, 18)

  ctx.fillStyle = 'rgba(56,189,248,0.95)'
  ctx.fillRect(10, 26, 10, 3)
  ctx.fillStyle = 'rgba(255,255,255,0.75)'
  ctx.fillText('Count', 26, 30)

  ctx.fillStyle = 'rgba(34,197,94,0.95)'
  ctx.fillRect(78, 26, 10, 3)
  ctx.fillStyle = 'rgba(255,255,255,0.75)'
  ctx.fillText('Avg Speed', 94, 30)

  if (!props.enabled) {
    ctx.fillStyle = 'rgba(255,255,255,0.55)'
    ctx.fillText('Statistics subscription disabled', 10, 48)
    return
  }

  const points = safePoints.value
  if (points.length < 2) {
    ctx.fillStyle = 'rgba(255,255,255,0.55)'
    ctx.fillText('Waiting for data…', 10, 48)
    return
  }

  const chartTop = 40
  const chartLeft = 10
  const chartRight = 10
  const chartBottom = 12
  const innerW = w - chartLeft - chartRight
  const innerH = h - chartTop - chartBottom

  // grid
  ctx.strokeStyle = 'rgba(255,255,255,0.06)'
  ctx.lineWidth = 1
  const gx = 6
  const gy = 4
  for (let i = 0; i <= gx; i++) {
    const x = chartLeft + (innerW * i) / gx
    ctx.beginPath()
    ctx.moveTo(x, chartTop)
    ctx.lineTo(x, chartTop + innerH)
    ctx.stroke()
  }
  for (let i = 0; i <= gy; i++) {
    const y = chartTop + (innerH * i) / gy
    ctx.beginPath()
    ctx.moveTo(chartLeft, y)
    ctx.lineTo(chartLeft + innerW, y)
    ctx.stroke()
  }

  const counts = points.map((p) => Number(p.vehicleCount) || 0)
  const speeds = points.map((p) => Number(p.avgSpeed) || 0)
  const maxCount = Math.max(1, ...counts)
  const maxSpeed = Math.max(1, ...speeds)

  const xs = points.map((_, i) => chartLeft + (innerW * i) / (points.length - 1))
  const yCount = counts.map((v) => chartTop + innerH - (innerH * v) / maxCount)
  const ySpeed = speeds.map((v) => chartTop + innerH - (innerH * v) / maxSpeed)

  drawLine(ctx, xs, yCount, 'rgba(56,189,248,0.95)')
  drawLine(ctx, xs, ySpeed, 'rgba(34,197,94,0.95)')

  // latest dot
  const lastX = xs[xs.length - 1]
  const lastY = yCount[yCount.length - 1]
  ctx.fillStyle = 'rgba(56,189,248,1)'
  ctx.beginPath()
  ctx.arc(lastX, lastY, 3, 0, Math.PI * 2)
  ctx.fill()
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
  () => [props.enabled, safePoints.value],
  () => draw(),
  { deep: true }
)
</script>

<template>
  <div ref="containerRef" class="h-full w-full">
    <canvas ref="canvasRef" class="h-full w-full" />
  </div>
</template>
