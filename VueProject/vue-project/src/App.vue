<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import HistoryModal from './components/HistoryModal.vue'
import RollingChart from './components/RollingChart.vue'
import TrafficMap from './components/TrafficMap.vue'
import TrafficLightIndicator from './components/TrafficLightIndicator.vue'
import DirectionalFlowRadar from './components/DirectionalFlowRadar.vue'
import StandbyScreen from './components/StandbyScreen.vue'
import SubscriptionsPanel from './components/SubscriptionsPanel.vue'
import PlayBackButton from './components/PlayBackButton.vue'
import { JUNCTION_BOX, LANE_CENTERS, SUMO_BOUNDARY } from './utils/sumoCrossMap'

// ===== WebSocket 实时连接 =====
const ws = ref(null)
const wsOnline = ref(false)
const latencyMs = ref(0)
let lastMessageTime = 0

// ===== Subscription panel =====
const subVehiclePositions = ref(true)
const subTrafficLights = ref(true)
const subStatistics = ref(true)

// Playback mode opens a modal with a separate history map (B)
const playbackMode = ref(false)

// ===== Real-time (background) data =====
const realTimeVehicles = ref([])

const trafficLight = ref({
  id: 'TL-01',
  phase: 0,
  state_string: 'GGrr',
})
let tlMockTimer = null

// Rolling chart points: { t, vehicleCount, avgSpeed }
const metricPoints = ref([])
let metricTimer = null

// ============================================================
// WebSocket 实时数据连接
// ============================================================
function initWebSocket() {
  const wsUrl = 'ws://localhost:8001/ws/live'
  console.log(`[WebSocket] 连接中: ${wsUrl}`)
  
  try {
    ws.value = new WebSocket(wsUrl)
    
    ws.value.onopen = () => {
      wsOnline.value = true
      console.log('[WebSocket] ✓ 连接成功')
      lastMessageTime = Date.now()
    }
    
    ws.value.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        
        // 计算延迟
        const now = Date.now()
        if (lastMessageTime > 0) {
          const interval = now - lastMessageTime
          latencyMs.value = Math.round(interval)
        }
        lastMessageTime = now
        
        // 更新实时数据
        updateRealTimeData(data)
      } catch (error) {
        console.error('[WebSocket] 数据解析错误:', error)
      }
    }
    
    ws.value.onerror = (error) => {
      wsOnline.value = false
      console.error('[WebSocket] 连接错误:', error)
    }
    
    ws.value.onclose = () => {
      wsOnline.value = false
      console.log('[WebSocket] 连接关闭，3秒后重连...')
      
      // 自动重连
      setTimeout(() => {
        if (!wsOnline.value) {
          console.log('[WebSocket] 尝试重新连接...')
          initWebSocket()
        }
      }, 3000)
    }
  } catch (error) {
    console.error('[WebSocket] 初始化错误:', error)
    wsOnline.value = false
  }
}

function updateRealTimeData(data) {
  if (data.type !== 'realtime') return
  
  // 转换车辆数据格式
  const worldMax = SUMO_BOUNDARY.maxX
  const to01 = (v) => v / worldMax
  
  realTimeVehicles.value = (data.vehicles || []).map(v => ({
    id: v.id,
    x: to01(v.x),
    y: to01(v.y),
    speed: v.speed,
    angle: v.angle,
    lane: v.lane,        // ✅ 保留lane字段，用于流量雷达图
    type: v.type || 'car'
  }))
  
  // 更新信号灯状态
  if (data.traffic_lights && data.traffic_lights.length > 0) {
    const tls = data.traffic_lights[0]
    trafficLight.value = {
      id: tls.id,
      phase: tls.phase,
      state_string: tls.state
    }
  }
}

function closeWebSocket() {
  if (ws.value) {
    console.log('[WebSocket] 主动关闭连接')
    ws.value.close()
    ws.value = null
    wsOnline.value = false
  }
}

// ===== History (modal) data =====
const historyVehicles = ref([])
let historyTracks = []

const historyMetricPoints = ref([])

// HistoryModal 组件引用（用于获取时间转换函数）
const historyModalRef = ref(null)

// 历史信号灯数据（改为响应式）
const historyTrafficLightsData = ref([])

const historyMeta = ref({
  startMs: Date.now(),
  endMs: Date.now(),
  dtMs: 200,
  frames: 0,
})

const historySpeed = ref(1)

function parseLocalDateTime(value) {
  const ms = Date.parse(value)
  return Number.isFinite(ms) ? ms : NaN
}

function clamp(n, min, max) {
  return Math.min(max, Math.max(min, n))
}

function pick(arr, rand) {
  return arr[Math.floor(rand() * arr.length)]
}

function lerp(a, b, t) {
  return a + (b - a) * t
}

function cubicBezier(p0, p1, p2, p3, t) {
  const u = 1 - t
  const tt = t * t
  const uu = u * u
  const uuu = uu * u
  const ttt = tt * t
  return {
    x: uuu * p0.x + 3 * uu * t * p1.x + 3 * u * tt * p2.x + ttt * p3.x,
    y: uuu * p0.y + 3 * uu * t * p1.y + 3 * u * tt * p2.y + ttt * p3.y,
  }
}

function normalizeWorldPoint(p) {
  const worldW = SUMO_BOUNDARY.maxX - SUMO_BOUNDARY.minX
  const worldH = SUMO_BOUNDARY.maxY - SUMO_BOUNDARY.minY
  return {
    x: (p.x - SUMO_BOUNDARY.minX) / worldW,
    y: (p.y - SUMO_BOUNDARY.minY) / worldH,
  }
}

function makeRoute(rand) {
  const sides = ['N', 'S', 'E', 'W']
  const from = pick(sides, rand)
  const turn = rand() < 0.6 ? 'S' : rand() < 0.85 ? 'R' : 'L' // mostly straight

  const toMap = {
    N: { S: 'S', R: 'W', L: 'E' },
    S: { S: 'N', R: 'E', L: 'W' },
    E: { S: 'W', R: 'N', L: 'S' },
    W: { S: 'E', R: 'S', L: 'N' },
  }
  return { from, to: toMap[from][turn], turn }
}

function laneCenterForSide(side, direction, rand) {
  // direction: 'in' (towards center) or 'out' (away from center)
  if (side === 'N') return pick(direction === 'in' ? LANE_CENTERS.n2c_x : LANE_CENTERS.c2n_x, rand)
  if (side === 'S') return pick(direction === 'in' ? LANE_CENTERS.s2c_x : LANE_CENTERS.c2s_x, rand)
  if (side === 'E') return pick(direction === 'in' ? LANE_CENTERS.e2c_y : LANE_CENTERS.c2e_y, rand)
  return pick(direction === 'in' ? LANE_CENTERS.w2c_y : LANE_CENTERS.c2w_y, rand)
}

function worldEdgePoint(side, laneCenter) {
  if (side === 'N') return { x: laneCenter, y: SUMO_BOUNDARY.maxY }
  if (side === 'S') return { x: laneCenter, y: SUMO_BOUNDARY.minY }
  if (side === 'E') return { x: SUMO_BOUNDARY.maxX, y: laneCenter }
  return { x: SUMO_BOUNDARY.minX, y: laneCenter }
}

function worldEntryPoint(side, laneCenter) {
  if (side === 'N') return { x: laneCenter, y: JUNCTION_BOX.max }
  if (side === 'S') return { x: laneCenter, y: JUNCTION_BOX.min }
  if (side === 'E') return { x: JUNCTION_BOX.max, y: laneCenter }
  return { x: JUNCTION_BOX.min, y: laneCenter }
}

function worldExitPoint(side, laneCenter) {
  // leaving junction towards side
  if (side === 'N') return { x: laneCenter, y: JUNCTION_BOX.max }
  if (side === 'S') return { x: laneCenter, y: JUNCTION_BOX.min }
  if (side === 'E') return { x: JUNCTION_BOX.max, y: laneCenter }
  return { x: JUNCTION_BOX.min, y: laneCenter }
}

function makeWorldPositionAt(route, laneIn, laneOut, u) {
  // u: 0..1 overall progress.
  // piecewise: approach (0..0.35), turn/through (0.35..0.65), depart (0.65..1)
  const u1 = 0.35
  const u2 = 0.65

  const start = worldEdgePoint(route.from, laneIn)
  const entry = worldEntryPoint(route.from, laneIn)
  const exit = worldExitPoint(route.to, laneOut)
  const end = worldEdgePoint(route.to, laneOut)

  if (u <= u1) {
    const t = u / u1
    return { x: lerp(start.x, entry.x, t), y: lerp(start.y, entry.y, t) }
  }

  if (u <= u2) {
    const t = (u - u1) / (u2 - u1)
    if (route.turn === 'S') {
      return { x: lerp(entry.x, exit.x, t), y: lerp(entry.y, exit.y, t) }
    }

    // turning: bezier through center-ish control points
    const c = { x: 100, y: 100 }
    const ctrl1 = {
      x: lerp(entry.x, c.x, 0.75),
      y: lerp(entry.y, c.y, 0.75),
    }
    const ctrl2 = {
      x: lerp(exit.x, c.x, 0.75),
      y: lerp(exit.y, c.y, 0.75),
    }
    return cubicBezier(entry, ctrl1, ctrl2, exit, t)
  }

  const t = (u - u2) / (1 - u2)
  return { x: lerp(exit.x, end.x, t), y: lerp(exit.y, end.y, t) }
}

function generateHistoryTracks(seed = 1, durationSec = 300) {
  // 可替换的“接口壳”：用 seed 生成可复现、且贴合 SUMO 十字路口车道的轨迹。
  const vehicleCount = 14
  const dtMs = 200
  const frames = clamp(Math.round((durationSec * 1000) / dtMs), 180, 1200)

  function rand() {
    seed = (seed * 1664525 + 1013904223) % 4294967296
    return seed / 4294967296
  }

  historyMeta.value = {
    ...historyMeta.value,
    dtMs,
    frames,
  }

  historyTracks = Array.from({ length: vehicleCount }, (_, i) => {
    const id = `H-${String(i + 1).padStart(2, '0')}`
    const type = rand() > 0.88 ? 'bus' : 'car'

    const route = makeRoute(rand)
    const laneIn = laneCenterForSide(route.from, 'in', rand)
    const laneOut = laneCenterForSide(route.to, 'out', rand)

    const track = Array.from({ length: frames }, (_, fi) => {
      const u = frames <= 1 ? 1 : fi / (frames - 1)
      const p = makeWorldPositionAt(route, laneIn, laneOut, u)
      return normalizeWorldPoint(p)
    })

    return { id, type, route, track }
  })
}

function clamp01(n) {
  return Math.min(1, Math.max(0, n))
}

function setHistoryProgress(progress) {
  // progress: 0..100
  const p = Math.min(100, Math.max(0, Number(progress)))
  const frames = historyTracks[0]?.track?.length ?? 0
  if (!frames) {
    historyVehicles.value = []
    return
  }

  const index = Math.round((p / 100) * (frames - 1))
  setHistoryFrame(index)
}

function setHistoryFrame(index) {
  const frames = historyTracks[0]?.track?.length ?? 0
  if (!frames) {
    historyVehicles.value = []
    historyMetricPoints.value = []
    return
  }

  const i = clamp(Number(index) || 0, 0, frames - 1)
  const prev = Math.max(0, i - 1)
  const dtSec = (historyMeta.value.dtMs || 200) / 1000

  const vehicles = historyTracks
    .map(({ id, type, track }) => {
      const currentFrame = track[i]
      const prevFrame = track[prev]
      
      // ⚠️ 过滤掉不可见的车辆（已离开路网）
      if (!currentFrame.visible) {
        return null
      }
      
      const dx = currentFrame.x - prevFrame.x
      const dy = currentFrame.y - prevFrame.y
      const angle = Math.atan2(dy, dx)
      const speed = Math.sqrt(dx * dx + dy * dy) / Math.max(1e-6, dtSec)
      
      return { 
        id, 
        type, 
        x: currentFrame.x, 
        y: currentFrame.y, 
        angle, 
        speed 
      }
    })
    .filter(v => v !== null)  // ✅ 移除null值（不可见的车辆）
  
  historyVehicles.value = vehicles

  // 更新信号灯状态（如果有历史信号灯数据）
  if (historyTrafficLightsData.value && i < historyTrafficLightsData.value.length) {
    const tlsData = historyTrafficLightsData.value[i]
    if (tlsData && tlsData.lights && tlsData.lights.length > 0) {
      // 更新主信号灯状态（取第一个信号灯）
      const mainTls = tlsData.lights[0]
      trafficLight.value = {
        id: mainTls.id || 'center',
        phase: mainTls.phase,
        state_string: mainTls.state
      }
      console.log('[setHistoryFrame] 第' + i + '帧信号灯: phase=' + mainTls.phase + ', state=' + mainTls.state)
    } else {
      console.warn('[setHistoryFrame] 第' + i + '帧信号灯数据格式错误:', tlsData)
    }
  } else {
    console.warn('[setHistoryFrame] 第' + i + '帧无信号灯数据 (数组长度: ' + (historyTrafficLightsData.value?.length || 0) + ')')
  }

  // rolling metrics for replay
  const startMs = historyMeta.value.startMs
  const dtMs = historyMeta.value.dtMs
  const from = Math.max(0, i - 119)
  const points = []
  for (let k = from; k <= i; k++) {
    const kkPrev = Math.max(0, k - 1)
    let sum = 0
    for (const t of historyTracks) {
      const dx = t.track[k].x - t.track[kkPrev].x
      const dy = t.track[k].y - t.track[kkPrev].y
      sum += Math.sqrt(dx * dx + dy * dy) / Math.max(1e-6, dtSec)
    }
    points.push({
      t: startMs + k * dtMs,
      vehicleCount: historyTracks.length,
      avgSpeed: sum / Math.max(1, historyTracks.length),
    })
  }
  historyMetricPoints.value = points
}

const realTimeTrafficLights = computed(() => {
  // 解析SUMO信号灯状态字符串（30个字符）
  const s = String(trafficLight.value.state_string ?? '').toUpperCase()
  
  let nsState = 'R'
  let ewState = 'R'
  
  if (s.length >= 24) {
    // 南北方向（N→S 和 S→N 直行）：
    // 北向南直行: 字符1-3 (n2c → c2s)
    // 南向北直行: 字符13-15 (s2c → c2n)
    const nsChars = s[1] + s[2] + s[3] + s[13] + s[14] + s[15]
    nsState = nsChars.includes('G') ? 'G' : nsChars.includes('Y') ? 'Y' : 'R'
    
    // 东西方向（E→W 和 W→E 直行）：
    // 东向西直行: 字符7-9 (e2c → c2w)
    // 西向东直行: 字符19-21 (w2c → c2e)
    const ewChars = s[7] + s[8] + s[9] + s[19] + s[20] + s[21]
    ewState = ewChars.includes('G') ? 'G' : ewChars.includes('Y') ? 'Y' : 'R'
  }

  // 注意：TrafficMap 的 drawTrafficLights 函数期望的是
  // 只包含 { id, state } 的数组，不需要 x, y 坐标
  // 它会调用 groupedPhaseStates 来解析并绘制信号条
  return [
    { id: 'TL-N', state: nsState },
    { id: 'TL-S', state: nsState },
    { id: 'TL-E', state: ewState },
    { id: 'TL-W', state: ewState },
  ]
})

const historyTrafficLights = computed(() => {
  // 历史回放模式下不显示实时信号灯，避免数据混淆
  if (!playbackMode.value) {
    return []
  }
  
  // 历史回放时，从历史数据中读取信号灯状态
  const frames = historyTracks[0]?.track?.length ?? 0
  if (!frames || !historyTrafficLightsData.value || historyTrafficLightsData.value.length === 0) {
    console.warn('[历史信号灯] 无数据: frames=' + frames + ', dataLength=' + (historyTrafficLightsData.value?.length || 0))
    return []
  }
  
  // 安全计算索引，确保不越界
  const index = Math.min(
    Math.max(0, Math.round((historyProgress.value / 100) * (frames - 1))),
    historyTrafficLightsData.value.length - 1
  )
  
  const tlsData = historyTrafficLightsData.value[index]
  
  if (!tlsData || !tlsData.lights || tlsData.lights.length === 0) {
    console.warn('[历史信号灯] 第' + index + '帧无信号灯数据')
    return []
  }
  
  // 从历史数据解析南北/东西信号灯状态
  const mainTls = tlsData.lights[0]
  const s = String(mainTls.state ?? '').toUpperCase()
  
  console.log('[历史信号灯] 第' + index + '帧: phase=' + mainTls.phase + ', state=' + s)
  
  let nsState = 'R'
  let ewState = 'R'
  
  if (s.length >= 24) {
    // 南北方向（N→S 和 S→N 直行）
    const nsChars = s[1] + s[2] + s[3] + s[13] + s[14] + s[15]
    nsState = nsChars.includes('G') ? 'G' : nsChars.includes('Y') ? 'Y' : 'R'
    
    // 东西方向（E→W 和 W→E 直行）
    const ewChars = s[7] + s[8] + s[9] + s[19] + s[20] + s[21]
    ewState = ewChars.includes('G') ? 'G' : ewChars.includes('Y') ? 'Y' : 'R'
  }
  
  console.log('[历史信号灯] 解析结果: NS=' + nsState + ', EW=' + ewState)
  
  // 注意：TrafficMap 的 drawTrafficLights 函数期望的是
  // 只包含 { id, state } 的数组，不需要 x, y 坐标
  // 它会调用 groupedPhaseStates 来解析并绘制信号条
  return [
    { id: 'TL-N', state: nsState },
    { id: 'TL-S', state: nsState },
    { id: 'TL-E', state: ewState },
    { id: 'TL-W', state: ewState },
  ]
})

function handleHistoryOpenChanged(nextOpen) {
  playbackMode.value = nextOpen
  
  if (nextOpen) {
    // 打开历史回放界面时，清空所有历史数据
    console.log('[历史回放] 清空所有数据...')
    
    // 清空轨迹数据
    historyTracks = []
    historyVehicles.value = []
    historyMetricPoints.value = []
    
    // 清空信号灯数据
    historyTrafficLightsData.value = []
    
    // 重置回放状态
    historyProgress.value = 0
    historyPlaying.value = false
    
    // 重置元数据（确保 frames = 0）
    historyMeta.value = {
      startMs: 0,
      endMs: 0,
      dtMs: 200,
      frames: 0
    }
    
    console.log('[历史回放] ✓ 数据已清空，等待查询...')
  } else {
    // 关闭历史回放界面时，暂停播放并清空数据
    console.log('[历史回放] 关闭界面')
    pauseHistory()
    
    // 关闭时也清空数据
    historyTracks = []
    historyVehicles.value = []
    historyMetricPoints.value = []
    historyTrafficLightsData.value = []
    historyProgress.value = 0
    
    // 重置元数据
    historyMeta.value = {
      startMs: 0,
      endMs: 0,
      dtMs: 200,
      frames: 0
    }
  }
}

function hashString(s) {
  let h = 2166136261
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

// ===== Playback controls (left sidebar) =====
const historyStartTime = ref(nowLocal())
const historyEndTime = ref(nowLocal())
const historyProgress = ref(0)
const historyPlaying = ref(false)
let historyTimer = null

function nowLocal() {
  const d = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  const yyyy = d.getFullYear()
  const mm = pad(d.getMonth() + 1)
  const dd = pad(d.getDate())
  const hh = pad(d.getHours())
  const mi = pad(d.getMinutes())
  return `${yyyy}-${mm}-${dd}T${hh}:${mi}`
}

async function queryHistory() {
  console.log('查询历史数据:', historyStartTime.value, '~', historyEndTime.value)
  
  // 检查 HistoryModal 组件引用
  if (!historyModalRef.value) {
    console.error('✗ HistoryModal 组件引用未找到')
    alert('系统错误：组件未加载')
    return
  }
  
  try {
    // 1. 从 HistoryModal 获取转换后的Unix时间戳（秒）
    const startTime = historyModalRef.value.unixStartTime
    const endTime = historyModalRef.value.unixEndTime
    
    const startDate = new Date(startTime * 1000).toLocaleString('zh-CN')
    const endDate = new Date(endTime * 1000).toLocaleString('zh-CN')
    console.log(`日历时间转换为Unix时间戳: ${startTime} (${startDate}) ~ ${endTime} (${endDate})`)
    
    // 参数验证
    if (startTime >= endTime) {
      alert('起始时间必须小于结束时间！')
      return
    }
    
    if (endTime - startTime > 3600) {
      alert('时间范围过大，单次查询不能超过3600秒（1小时）')
      return
    }
    
    // 2. 调用后端 API
    console.log(`正在请求: http://localhost:8001/api/history?start_time=${startTime}&end_time=${endTime}`)
    
    const response = await fetch(
      `http://localhost:8001/api/history?start_time=${startTime}&end_time=${endTime}`
    )
    
    if (!response.ok) {
      throw new Error(`HTTP错误: ${response.status}`)
    }
    
    const result = await response.json()
    
    // 3. 检查返回结果
    if (!result.success) {
      throw new Error('后端返回查询失败')
    }
    
    console.log('✓ 历史数据查询成功:', result.meta)
    
    // 4. 转换数据格式：后端格式 → 前端 historyTracks 格式
    const historyData = result.data
    const timestamps = Object.keys(historyData).sort((a, b) => parseFloat(a) - parseFloat(b))
    
    if (timestamps.length === 0) {
      alert('该时间范围内没有数据，请调整时间范围')
      return
    }
    
    // 收集所有车辆ID
    const vehicleIdSet = new Set()
    timestamps.forEach(ts => {
      historyData[ts].vehicles.forEach(v => vehicleIdSet.add(v.id))
    })
    
    // 转换为 historyTracks 格式：每辆车一条轨迹
    const worldMax = SUMO_BOUNDARY.maxX
    const to01 = (v) => v / worldMax
    
    historyTracks = Array.from(vehicleIdSet).map(vehId => {
      const track = timestamps.map(ts => {
        const frameVehicles = historyData[ts].vehicles
        const veh = frameVehicles.find(v => v.id === vehId)
        
        if (veh) {
          // 车辆存在于当前帧
          return {
            x: to01(veh.x),
            y: to01(veh.y),
            speed: veh.speed,
            angle: veh.angle,
            visible: true  // ✅ 标记为可见
          }
        } else {
          // ⚠️ 车辆不存在于该帧（已离开路网），标记为不可见
          return {
            x: -10,  // 移到屏幕外
            y: -10,
            speed: 0,
            angle: 0,
            visible: false  // ✅ 标记为不可见
          }
        }
      })
      
      return {
        id: vehId,
        type: 'car',
        track: track
      }
    })
    
    // 5. 保存信号灯数据（按timestamps组织）
    console.log('[queryHistory] 开始保存信号灯数据...')
    historyTrafficLightsData.value = timestamps.map((ts, idx) => {
      const lights = historyData[ts].traffic_lights || []
      
      // 数据库返回的字段：id, phase, state
      // 前端需要的字段：id, phase, state
      const processedLights = lights.map(tl => {
        const result = {
          id: tl.id || 'center',
          phase: tl.phase,
          state: tl.state
        }
        if (idx === 0 || idx % 50 === 0) {
          console.log(`  帧${idx} (t=${ts}s): id=${result.id}, phase=${result.phase}, state=${result.state}`)
        }
        return result
      })
      
      return {
        timestamp: parseFloat(ts),
        lights: processedLights
      }
    })
    console.log(`✓ 信号灯数据保存完成: ${historyTrafficLightsData.value.length} 帧`)
    console.log(`  第0帧示例:`, historyTrafficLightsData.value[0])
    
    // 6. 设置元数据
    const startMs = startTime * 1000
    const endMs = endTime * 1000
    const dtMs = timestamps.length > 1 
      ? (endMs - startMs) / (timestamps.length - 1) 
      : 200
    
    historyMeta.value = {
      startMs: startMs,
      endMs: endMs,
      dtMs: dtMs,
      frames: timestamps.length
    }
    
    // 7. 重置回放状态
    historyProgress.value = 0
    setHistoryProgress(0)
    
    console.log(`✓ 共加载 ${timestamps.length} 帧数据, ${vehicleIdSet.size} 辆车`)
    console.log(`  时间范围: ${timestamps[0]}s ~ ${timestamps[timestamps.length - 1]}s`)
    console.log(`  信号灯数据帧: ${historyTrafficLightsData.value.length} 帧`)
    
  } catch (error) {
    console.error('✗ 历史数据查询失败:', error)
    alert(`查询失败: ${error.message}`)
  }
}

function scrubHistory(p) {
  historyProgress.value = Number(p)
  setHistoryProgress(historyProgress.value)
}

function playHistory() {
  if (historyTimer) return
  historyPlaying.value = true
  historyTimer = window.setInterval(() => {
    const step = Math.max(0.25, Number(historySpeed.value) || 1)
    const next = Math.min(100, historyProgress.value + step)
    scrubHistory(next)
    if (next >= 100) pauseHistory()
  }, 40)
}

function pauseHistory() {
  historyPlaying.value = false
  if (!historyTimer) return
  window.clearInterval(historyTimer)
  historyTimer = null
}

function toggleHistoryPlay() {
  if (historyPlaying.value) pauseHistory()
  else playHistory()
}

function stopHistory() {
  pauseHistory()
  scrubHistory(0)
}

// ===== 信号灯控制 =====
const controlLoading = ref(false)
const controlMessage = ref('')
const controlMessageType = ref('') // 'success' or 'error'

async function controlTLS(tlsId, phaseIndex) {
  controlLoading.value = true
  controlMessage.value = ''
  controlMessageType.value = ''
  
  try {
    const response = await fetch('http://localhost:8001/api/control/tls', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        tls_id: tlsId,
        phase_index: phaseIndex
      })
    })
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({ detail: 'Unknown error' }))
      throw new Error(errorData.detail || `HTTP ${response.status}`)
    }
    
    const result = await response.json()
    controlMessage.value = `✓ ${result.message}`
    controlMessageType.value = 'success'
    
  } catch (error) {
    controlMessage.value = `✗ ${error.message}`
    controlMessageType.value = 'error'
    console.error('[Control] 指令发送失败:', error)
  } finally {
    controlLoading.value = false
    
    // 3秒后清除提示
    setTimeout(() => {
      controlMessage.value = ''
      controlMessageType.value = ''
    }, 3000)
  }
}

onMounted(() => {
  // 启动WebSocket实时数据连接
  initWebSocket()

  // 信号灯mock切换（仅供测试，实际由WebSocket推送）
  const tlMockTimer = window.setInterval(() => {
    // 如果WebSocket未连接，使用mock数据
    if (!wsOnline.value) {
      trafficLight.value.phase = (trafficLight.value.phase + 1) % 4
      const phase = trafficLight.value.phase
      trafficLight.value.state_string = phase % 2 === 0 ? 'GGrr' : 'rrGG'
    }
  }, 2500)

  // 统计数据采集（基于实时WebSocket数据）
  const metricTimer = window.setInterval(() => {
    const point = {
      t: Date.now(),
      vehicleCount: realTimeVehicles.value.length,
      avgSpeed: avgSpeed.value,
    }
    const next = metricPoints.value.concat([point])
    metricPoints.value = next.slice(-120)
  }, 800)

  // 不再预先生成mock数据，由用户主动查询
})

onBeforeUnmount(() => {
  closeWebSocket()
  if (metricTimer) window.clearInterval(metricTimer)
  stopHistory()
})

const showVehicles = computed(() => subVehiclePositions.value)
// 地图上的信号灯依旧显示（车辆实时分布也能看到相位/灯色），
// 左侧订阅按钮 "Traffic Lights" 用于控制右侧右下角的 Canvas 指示器。
const showTrafficLightsOnMap = computed(() => true)

const totalVehicles = computed(() => realTimeVehicles.value.length)
const avgSpeed = computed(() => {
  if (!subStatistics.value) return 0
  const list = realTimeVehicles.value
  if (!list.length) return 0
  const sum = list.reduce((acc, v) => acc + (Number(v.speed) || 0), 0)
  return sum / list.length
})
const trafficLightState = computed(() => trafficLight.value.state_string)
</script>

<template>
  <div class="min-h-screen bg-slate-950 text-slate-100">
    <!-- 待机页面（WebSocket 离线时显示） -->
    <StandbyScreen v-if="!wsOnline" :ws-online="wsOnline" :latency-ms="latencyMs" />

    <!-- 主界面（WebSocket 在线时显示） -->
    <div v-else>
      <!-- Header -->
      <header class="flex h-14 items-center justify-between border-b border-white/10 px-5">
      <div class="text-base font-semibold tracking-wide">
        车-路-云一体化智能交通云控平台
      </div>
      <div class="flex items-center gap-4 text-sm">
        <div class="flex items-center gap-2">
          <span
            class="h-2.5 w-2.5 rounded-full"
            :class="wsOnline ? 'bg-emerald-400' : 'bg-rose-400'"
          />
          <span class="text-white/80">{{ wsOnline ? 'Online' : 'Offline' }}</span>
        </div>
        <div class="text-white/70">Latency: <span class="text-white">{{ latencyMs }}ms</span></div>
      </div>
    </header>

    <!-- Body -->
    <div class="grid h-[calc(100vh-56px)] grid-cols-12 gap-3 p-3">
      <!-- Left sidebar -->
      <aside class="col-span-12 overflow-auto rounded-xl bg-slate-900/50 p-4 ring-1 ring-white/10 md:col-span-3">
        <div class="text-sm font-semibold text-white/90">Control Panel</div>

        <SubscriptionsPanel
          v-model:vehicles="subVehiclePositions"
          v-model:trafficLights="subTrafficLights"
          v-model:statistics="subStatistics"
          title="SUBSCRIPTIONS"
        />

        <section class="mt-6">
          <div class="flex items-center justify-between">
            <div class="text-xs font-semibold tracking-wider text-white/60">PLAYBACK MODE</div>
            <PlayBackButton v-model="playbackMode" />
          </div>
        </section>

        <section class="mt-6">
          <div class="text-xs font-semibold tracking-wider text-white/60">TRAFFIC LIGHT CONTROL</div>
          
          <!-- 南北相位控制 -->
          <div class="mt-3">
            <div class="mb-1.5 text-xs text-white/50">North-South Phase</div>
            <div class="grid grid-cols-2 gap-2">
              <button
                type="button"
                class="rounded-md bg-emerald-500/15 px-3 py-2 text-sm text-emerald-200 ring-1 ring-emerald-400/20 hover:bg-emerald-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="controlLoading"
                @click="controlTLS('center', 0)"
              >
                NS Green
              </button>
              <button
                type="button"
                class="rounded-md bg-rose-500/15 px-3 py-2 text-sm text-rose-200 ring-1 ring-rose-400/20 hover:bg-rose-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="controlLoading"
                @click="controlTLS('center', 2)"
              >
             NS Red
              </button>
            </div>
          </div>
          
          <!-- 东西相位控制 -->
          <div class="mt-3">
            <div class="mb-1.5 text-xs text-white/50">East-West Phase</div>
            <div class="grid grid-cols-2 gap-2">
              <button
                type="button"
                class="rounded-md bg-emerald-500/15 px-3 py-2 text-sm text-emerald-200 ring-1 ring-emerald-400/20 hover:bg-emerald-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="controlLoading"
                @click="controlTLS('center', 2)"
              >
                EW Green
              </button>
              <button
                type="button"
                class="rounded-md bg-rose-500/15 px-3 py-2 text-sm text-rose-200 ring-1 ring-rose-400/20 hover:bg-rose-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="controlLoading"
                @click="controlTLS('center', 0)"
              >
                EW Red
              </button>
            </div>
          </div>
          
          <!-- 控制状态提示 -->
          <div v-if="controlMessage" class="mt-3">
            <div
              class="rounded-md px-3 py-2 text-xs"
              :class="controlMessageType === 'success' 
                ? 'bg-emerald-500/15 text-emerald-200 ring-1 ring-emerald-400/20' 
                : 'bg-rose-500/15 text-rose-200 ring-1 ring-rose-400/20'"
            >
              {{ controlMessage }}
            </div>
          </div>
          
          <!-- 加载提示 -->
          <div v-if="controlLoading" class="mt-2 text-xs text-white/50 text-center">
            <span class="inline-block animate-spin">⚙️</span> Sending command...
          </div>
        </section>
      </aside>

      <!-- Center map -->
      <main class="col-span-12 min-h-0 overflow-hidden rounded-xl bg-slate-900/30 ring-1 ring-white/10 md:col-span-6">
        <div class="flex h-full flex-col">
          <div class="min-h-0 flex-1 border-b border-white/10">
            <TrafficMap
              :vehicles="realTimeVehicles"
              :traffic-lights="realTimeTrafficLights"
              :show-vehicles="showVehicles"
              :show-traffic-lights="showTrafficLightsOnMap"
            />
          </div>
          <div class="min-h-0 flex-1">
            <RollingChart :points="metricPoints" :enabled="subStatistics" />
          </div>
        </div>
      </main>

      <!-- Right stats -->
      <aside class="relative col-span-12 flex min-h-0 flex-col overflow-hidden rounded-xl bg-slate-900/50 p-4 ring-1 ring-white/10 md:col-span-3">
        <div class="min-h-0 flex-1 overflow-auto">
          <div class="text-sm font-semibold text-white/90">Real-time Stats</div>

          <div class="mt-4 grid grid-cols-1 gap-3">
          <div class="rounded-lg bg-black/20 p-2 ring-1 ring-white/10">
        <div class="text-xs text-white/60">Total Vehicles</div>
        <div class="mt-1 text-2xl font-semibold">{{ subStatistics ? totalVehicles : '--' }}</div>
          </div>
          <div class="rounded-lg bg-black/20 p-1 ring-1 ring-white/10">
        <div class="text-xs text-white/60">Average Speed</div>
        <div class="mt-1 text-2xl font-semibold">
          {{ subStatistics ? avgSpeed.toFixed(1) : '--' }}
          <span class="text-sm font-normal text-white/60">m/s</span>
        </div>
          </div>

          <!-- 路口流量雷达图 -->
          <div class="rounded-lg bg-black/20 p-2 ring-1 ring-white/10">
            <div class="mb-1 text-xs font-semibold tracking-wider text-white/60">DIRECTIONAL FLOW</div>
            <div class="aspect-square w-full max-h-64 overflow-hidden rounded-lg bg-black/10">
              <DirectionalFlowRadar :vehicles="realTimeVehicles" :enabled="subStatistics" />
            </div>
          </div>

          <!-- 右侧滚动图已移动到中间区域下半屏 -->
          </div>
        </div>

        <!-- 右侧下方：正方形十字路口信号灯面板（受 Traffic Lights 订阅控制） -->
        <div class="mt-auto pt-4">
          <div class="mb-2 text-xs font-semibold tracking-wider text-white/60">TRAFFIC LIGHTS PANEL</div>
          <div class="aspect-square w-full overflow-hidden rounded-xl bg-black/20 ring-1 ring-white/10">
            <TrafficLightIndicator :enabled="subTrafficLights" :traffic-light="trafficLight" />
          </div>
        </div>
      </aside>
    </div>

    <!-- History replay modal: separate map only; controls live in left sidebar -->
    <HistoryModal
      ref="historyModalRef"
      :open="playbackMode"
      :show-vehicles="showVehicles"
      :show-traffic-lights="showTrafficLightsOnMap"
      :vehicles="historyVehicles"
      :traffic-lights="historyTrafficLights"
      :progress="historyProgress"
      :start-ms="historyMeta.startMs"
      :end-ms="historyMeta.endMs"
      :start-time="historyStartTime"
      :end-time="historyEndTime"
      :playing="historyPlaying"
      :speed="historySpeed"
      @update:start-time="(v) => (historyStartTime = v)"
      @update:end-time="(v) => (historyEndTime = v)"
      @update:speed="(v) => (historySpeed = v)"
      @query="queryHistory"
      @toggle-play="toggleHistoryPlay"
      @stop="stopHistory"
      @scrub="scrubHistory"
      @update:open="handleHistoryOpenChanged"
    />
    </div>
  </div>
</template>
