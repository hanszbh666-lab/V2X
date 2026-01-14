<script setup>
import { Dialog, DialogPanel, DialogTitle, TransitionChild, TransitionRoot } from '@headlessui/vue'
import { computed, ref } from 'vue'
import TrafficMap from './TrafficMap.vue'

const props = defineProps({
  open: { type: Boolean, required: true },
  vehicles: { type: Array, default: () => [] },
  trafficLights: { type: Array, default: () => [] },
  showVehicles: { type: Boolean, default: true },
  showTrafficLights: { type: Boolean, default: true },
  progress: { type: Number, default: 0 },
  startMs: { type: Number, default: 0 },
  endMs: { type: Number, default: 0 },
  startTime: { type: String, default: '' },
  endTime: { type: String, default: '' },
  playing: { type: Boolean, default: false },
  speed: { type: Number, default: 1 },
})

const emit = defineEmits([
  'update:open',
  'scrub',
  'update:startTime',
  'update:endTime',
  'update:speed',
  'query',
  'togglePlay',
  'stop',
])

// ============================================================
// 日历时间 → Unix时间戳 转换
// ============================================================
/**
 * 将日历时间（datetime-local格式）转换为Unix时间戳（秒）
 * @param {string} datetimeLocal - 格式如 "2024-01-07T14:00:00"
 * @returns {number} Unix时间戳（秒）
 */
function dateTimeToUnixTimestamp(datetimeLocal) {
  if (!datetimeLocal) return 0
  try {
    const date = new Date(datetimeLocal)
    return Math.floor(date.getTime() / 1000) // 毫秒转秒
  } catch (error) {
    console.error('日历时间转换失败:', error)
    return 0
  }
}

/**
 * 将Unix时间戳（秒）转换为日历时间（用于显示）
 * @param {number} unixTimestamp - Unix时间戳（秒）
 * @returns {Date} 日历时间对象
 */
function unixTimestampToDateTime(unixTimestamp) {
  return new Date(unixTimestamp * 1000)
}

// 计算Unix时间戳（秒）- 用于传递给父组件查询
const unixStartTime = computed(() => dateTimeToUnixTimestamp(props.startTime))
const unixEndTime = computed(() => dateTimeToUnixTimestamp(props.endTime))

// 显示转换后的时间戳（仅用于UI显示）
const displayStartTimestamp = computed(() => {
  const ts = unixStartTime.value
  return ts > 0 ? new Date(ts * 1000).toLocaleString('zh-CN') : '--'
})
const displayEndTimestamp = computed(() => {
  const ts = unixEndTime.value
  return ts > 0 ? new Date(ts * 1000).toLocaleString('zh-CN') : '--'
})

// 暴露给父组件使用（父组件可以通过 ref 访问这些值）
defineExpose({
  unixStartTime,
  unixEndTime,
  dateTimeToUnixTimestamp,
  unixTimestampToDateTime
})

const timelineRef = ref(null)
const dragging = ref(false)

const safeProgress = computed(() => {
  const p = Number(props.progress)
  return Number.isFinite(p) ? Math.min(100, Math.max(0, p)) : 0
})

const currentMs = computed(() => {
  const s = Number(props.startMs)
  const e = Number(props.endMs)
  if (!Number.isFinite(s) || !Number.isFinite(e) || e <= s) return 0
  return Math.round(s + (safeProgress.value / 100) * (e - s))
})

function formatTime(ms) {
  if (!ms) return '--:--:-- --:--:--'
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

const labelStart = computed(() => formatTime(props.startMs))
const labelEnd = computed(() => formatTime(props.endMs))
const labelNow = computed(() => formatTime(currentMs.value))

function scrubFromClientX(clientX) {
  const el = timelineRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  const x = Math.min(rect.right, Math.max(rect.left, clientX))
  const p = ((x - rect.left) / Math.max(1, rect.width)) * 100
  emit('scrub', p)
}

function onPointerDown(e) {
  dragging.value = true
  e.currentTarget?.setPointerCapture?.(e.pointerId)
  scrubFromClientX(e.clientX)
}

function onPointerMove(e) {
  if (!dragging.value) return
  scrubFromClientX(e.clientX)
}

function onPointerUp() {
  dragging.value = false
}

function closeModal() {
  emit('update:open', false)
}

function emitScrub(v) {
  emit('scrub', Number(v))
}
</script>

<template>
  <TransitionRoot as="template" :show="open">
    <Dialog as="div" class="relative z-50" @close="closeModal">
      <TransitionChild
        as="template"
        enter="ease-out duration-200"
        enter-from="opacity-0"
        enter-to="opacity-100"
        leave="ease-in duration-150"
        leave-from="opacity-100"
        leave-to="opacity-0"
      >
        <div class="fixed inset-0 bg-black/50" />
      </TransitionChild>

      <div class="fixed inset-0 overflow-y-auto">
        <div class="flex min-h-full items-center justify-center p-6">
          <TransitionChild
            as="template"
            enter="ease-out duration-200"
            enter-from="opacity-0 scale-95"
            enter-to="opacity-100 scale-100"
            leave="ease-in duration-150"
            leave-from="opacity-100 scale-100"
            leave-to="opacity-0 scale-95"
          >
            <DialogPanel
              class="flex h-[80vh] w-[80vw] flex-col overflow-hidden rounded-xl bg-slate-950 text-white shadow-2xl ring-1 ring-white/10"
            >
              <div class="flex items-center justify-between border-b border-white/10 px-5 py-3">
                <DialogTitle class="text-base font-semibold">
                  历史车迹回放
                </DialogTitle>
                <button
                  type="button"
                  class="rounded-md bg-white/10 px-3 py-1.5 text-sm hover:bg-white/15"
                  @click="closeModal"
                >
                  返回
                </button>
              </div>

              <!-- Playback controls (moved from main page into modal) -->
              <div class="border-b border-white/10 bg-black/20 px-5 py-3">
                <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <label class="text-xs text-white/70">
                    <div class="mb-1 flex items-center justify-between">
                      <span>Start Time</span>
                      <span class="text-sky-400 text-[10px]">{{ displayStartTimestamp }}</span>
                    </div>
                    <input
                      :value="startTime"
                      type="datetime-local"
                      class="w-full rounded-md bg-white/10 px-3 py-2 text-sm text-white outline-none ring-1 ring-white/10 focus:ring-white/30"
                      @input="(e) => emit('update:startTime', e.target.value)"
                    />
                  </label>
                  <label class="text-xs text-white/70">
                    <div class="mb-1 flex items-center justify-between">
                      <span>End Time</span>
                      <span class="text-sky-400 text-[10px]">{{ displayEndTimestamp }}</span>
                    </div>
                    <input
                      :value="endTime"
                      type="datetime-local"
                      class="w-full rounded-md bg-white/10 px-3 py-2 text-sm text-white outline-none ring-1 ring-white/10 focus:ring-white/30"
                      @input="(e) => emit('update:endTime', e.target.value)"
                    />
                  </label>
                </div>

                <div class="mt-3 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    class="rounded-md bg-sky-500/20 px-3 py-2 text-sm font-medium text-sky-200 ring-1 ring-sky-400/30 hover:bg-sky-500/25"
                    @click="emit('query')"
                  >
                    Search
                  </button>
                  <button
                    type="button"
                    class="rounded-md bg-white/10 px-3 py-2 text-sm hover:bg-white/15"
                    @click="emit('togglePlay')"
                  >
                    {{ playing ? 'Pause' : 'Play' }}
                  </button>
                  <button
                    type="button"
                    class="rounded-md bg-white/10 px-3 py-2 text-sm hover:bg-white/15"
                    @click="emit('stop')"
                  >
                    Stop
                  </button>

                  <label class="ml-auto flex items-center gap-2 text-xs text-white/70">
                    <span>Speed</span>
                    <select
                      :value="speed"
                      class="rounded-md bg-slate-900 text-white px-2 py-2 text-sm text-white outline-none ring-1 ring-white/10 focus:ring-white/30"
                      @change="(e) => emit('update:speed', Number(e.target.value))"
                    >
                      <option :value="0.5">0.5x</option>
                      <option :value="1">1x</option>
                      <option :value="2">2x</option>
                      <option :value="4">4x</option>
                    </select>
                  </label>
                </div>
              </div>

              <div class="min-h-0 flex-1">
                <TrafficMap
                  :vehicles="vehicles"
                  :traffic-lights="trafficLights"
                  :show-vehicles="showVehicles"
                  :show-traffic-lights="showTrafficLights"
                />
              </div>

              <!-- Timeline (modal-only): click/drag to scrub -->
              <div class="border-t border-white/10 bg-black/20 px-5 py-3">
                <div class="mb-2 flex items-center justify-between text-xs text-white/60">
                  <span>{{ labelStart }}</span>
                  <span class="text-white/80">{{ labelNow }}</span>
                  <span>{{ labelEnd }}</span>
                </div>

                <div
                  ref="timelineRef"
                  class="relative h-3 w-full cursor-pointer rounded-full bg-white/10"
                  @pointerdown="onPointerDown"
                  @pointermove="onPointerMove"
                  @pointerup="onPointerUp"
                  @pointercancel="onPointerUp"
                >
                  <div
                    class="absolute inset-y-0 left-0 rounded-full bg-sky-400/40"
                    :style="{ width: `${safeProgress}%` }"
                  />
                  <div
                    class="absolute top-1/2 h-4 w-4 -translate-y-1/2 rounded-full bg-sky-300 ring-2 ring-black/40"
                    :style="{ left: `calc(${safeProgress}% - 0.5rem)` }"
                  />
                </div>

                <div class="mt-2 text-right text-xs text-white/60">{{ Math.round(safeProgress) }}%</div>
              </div>
            </DialogPanel>
          </TransitionChild>
        </div>
      </div>
    </Dialog>
  </TransitionRoot>
</template>