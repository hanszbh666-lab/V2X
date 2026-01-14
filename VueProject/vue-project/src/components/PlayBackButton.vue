<script setup>
const modelValue = defineModel({ type: Boolean, default: false })

function toggleMode() {
  modelValue.value = !modelValue.value
}
</script>

<template>
  <button
    type="button"
    class="playback-btn"
    :class="{ active: modelValue }"
    @click="toggleMode"
  >
    {{ modelValue ? 'ON' : 'Enter' }}
  </button>
</template>

<style scoped>
.playback-btn {
  padding: 0.35rem 0.85rem;
  text-transform: uppercase;
  border-radius: 6px;
  font-size: 0.75rem;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.5);
  text-shadow: none;
  background: transparent;
  cursor: pointer;
  box-shadow: transparent;
  border: 1px solid rgba(255, 255, 255, 0.5);
  transition: all 0.3s ease;
  user-select: none;
  min-width: 48px;
}

.playback-btn:hover {
  color: #ffffff;
  background: rgba(0, 140, 255, 0.15);
  border: 1px solid #09f13f;
  text-shadow: 0 0 5px #ffffff, 0 0 10px #ffffff;
  box-shadow: 0 0 5px #09f13f, 0 0 15px #09f13f, 0 0 30px #09f13f;
}

.playback-btn.active {
  color: #ffffff;
  background: #09f13f;
  border: 1px solid #09f13f;
  text-shadow: 0 0 5px #ffffff, 0 0 10px #ffffff, 0 0 20px #ffffff;
  box-shadow: 0 0 5px #09f13f, 0 0 20px #09f13f, 0 0 50px #09f13f,
    0 0 100px #09f13f;
}

.playback-btn.active:hover {
  box-shadow: 0 0 8px #09f13f, 0 0 25px #09f13f, 0 0 60px #09f13f,
    0 0 120px #09f13f;
}
</style>
