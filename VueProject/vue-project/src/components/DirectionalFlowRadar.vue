<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  vehicles: { type: Array, default: () => [] },
  enabled: { type: Boolean, default: true },
})

const containerRef = ref(null)
const canvasRef = ref(null)

let resizeObserver = null
let raf = null

// 从lane_id判断车辆方向
function getDirection(laneId) {
  const lane = String(laneId ?? '').toLowerCase()
  if (lane.includes('n2c')) return 'N'
  if (lane.includes('s2c')) return 'S'
  if (lane.includes('e2c')) return 'E'
  if (lane.includes('w2c')) return 'W'
  return null
}

// 统计四个方向的车辆数
const flowData = computed(() => {
  if (!props.enabled || !props.vehicles) {
    return { N: 0, S: 0, E: 0, W: 0 }
  }

  const counts = { N: 0, S: 0, E: 0, W: 0 }
  
  for (const veh of props.vehicles) {
    const dir = getDirection(veh.lane)
    if (dir) counts[dir]++
  }
  
  return counts
})

const maxFlow = computed(() => {
  const values = Object.values(flowData.value)
  return Math.max(...values, 1) // 至少为1，避免除零
})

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

function draw() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const w = canvas.clientWidth
  const h = canvas.clientHeight
  const cx = w / 2 + 15
  const cy = h / 2
  const maxRadius = Math.min(w, h) / 2 - 35

  // 清空画布
  ctx.clearRect(0, 0, w, h)

  if (!props.enabled) {
    // 禁用状态：显示提示
    ctx.fillStyle = 'rgba(255,255,255,0.3)'
    ctx.font = '12px system-ui'
    ctx.textAlign = 'center'
    ctx.fillText('Subscription disabled', cx, cy)
    return
  }

  // 绘制背景圆环
  const rings = 3
  for (let i = 1; i <= rings; i++) {
    const r = (maxRadius / rings) * i
    ctx.beginPath()
    ctx.arc(cx, cy, r, 0, Math.PI * 2)
    ctx.strokeStyle = `rgba(255,255,255,${0.05 + i * 0.02})`
    ctx.lineWidth = 1
    ctx.stroke()
  }

  // 绘制十字分隔线
  ctx.strokeStyle = 'rgba(255,255,255,0.1)'
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(cx, cy - maxRadius)
  ctx.lineTo(cx, cy + maxRadius)
  ctx.moveTo(cx - maxRadius, cy)
  ctx.lineTo(cx + maxRadius, cy)
  ctx.stroke()

  // 四个方向的数据
  const directions = [
    { key: 'N', angle: -Math.PI / 2, label: 'North', color: '#3b82f6' },
    { key: 'E', angle: 0, label: 'East', color: '#10b981' },
    { key: 'S', angle: Math.PI / 2, label: 'South', color: '#f59e0b' },
    { key: 'W', angle: Math.PI, label: 'West', color: '#ef4444' },
  ]

  const max = maxFlow.value

  // 绘制雷达区域
  ctx.save()
  ctx.globalAlpha = 0.6
  ctx.beginPath()
  for (let i = 0; i < directions.length; i++) {
    const dir = directions[i]
    const count = flowData.value[dir.key]
    const ratio = count / max
    const r = maxRadius * ratio

    const x = cx + Math.cos(dir.angle) * r
    const y = cy + Math.sin(dir.angle) * r

    if (i === 0) {
      ctx.moveTo(x, y)
    } else {
      ctx.lineTo(x, y)
    }
  }
  ctx.closePath()
  
  // 渐变填充
  const gradient = ctx.createRadialGradient(cx, cy, 0, cx, cy, maxRadius)
  gradient.addColorStop(0, 'rgba(56,189,248,0.3)')
  gradient.addColorStop(1, 'rgba(56,189,248,0.05)')
  ctx.fillStyle = gradient
  ctx.fill()
  
  ctx.strokeStyle = 'rgba(56,189,248,0.8)'
  ctx.lineWidth = 2
  ctx.stroke()
  ctx.restore()

  // 绘制方向标签和数值
  ctx.font = 'bold 11px system-ui'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'

  directions.forEach(dir => {
    const count = flowData.value[dir.key]
    const ratio = count / max
    const labelRadius = maxRadius + 15
    const dotRadius = maxRadius * ratio

    const labelX = cx + Math.cos(dir.angle) * labelRadius
    const labelY = cy + Math.sin(dir.angle) * labelRadius
    const dotX = cx + Math.cos(dir.angle) * dotRadius
    const dotY = cy + Math.sin(dir.angle) * dotRadius

    // 绘制端点
    ctx.beginPath()
    ctx.arc(dotX, dotY, 4, 0, Math.PI * 2)
    ctx.fillStyle = dir.color
    ctx.fill()
    ctx.strokeStyle = 'rgba(0,0,0,0.3)'
    ctx.lineWidth = 1.5
    ctx.stroke()

    // 绘制标签
    ctx.fillStyle = 'rgba(255,255,255,0.9)'
    ctx.fillText(`${dir.key}`, labelX, labelY - 8)
    ctx.fillStyle = dir.color
    ctx.fillText(`${count}`, labelX, labelY + 6)
  })

}

function scheduleDraw() {
  if (raf) return
  raf = window.requestAnimationFrame(() => {
    draw()
    raf = null
  })
}

onMounted(() => {
  resizeCanvasToContainer()
  draw()

  resizeObserver = new ResizeObserver(() => {
    resizeCanvasToContainer()
    scheduleDraw()
  })

  if (containerRef.value) resizeObserver.observe(containerRef.value)
})

onBeforeUnmount(() => {
  if (resizeObserver) resizeObserver.disconnect()
  if (raf) window.cancelAnimationFrame(raf)
})

watch(
  () => [flowData.value, props.enabled],
  () => scheduleDraw(),
  { deep: true }
)
</script>

<template>
  <div ref="containerRef" class="h-full w-full">
    <canvas ref="canvasRef" class="h-full w-full" />
  </div>
</template>
