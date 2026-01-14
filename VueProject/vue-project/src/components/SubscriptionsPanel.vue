<script setup>
defineProps({
  title: {
    type: String,
    default: 'SUBSCRIPTIONS'
  }
})

const vehicles = defineModel('vehicles', { type: Boolean, default: true })
const trafficLights = defineModel('trafficLights', { type: Boolean, default: true })
const statistics = defineModel('statistics', { type: Boolean, default: true })
</script>

<template>
  <section class="mt-4">
    <div class="mb-3 text-xs font-semibold tracking-wider text-white/60">{{ title }}</div>
    
    <!-- Vehicle Positions -->
    <div class="mb-3 flex items-center justify-between">
      <span class="text-sm text-white/80">Vehicle Positions</span>
      <label class="switch">
        <input v-model="vehicles" type="checkbox">
        <span class="slider"></span>
      </label>
    </div>

    <!-- Traffic Lights -->
    <div class="mb-3 flex items-center justify-between">
      <span class="text-sm text-white/80">Traffic Lights</span>
      <label class="switch">
        <input v-model="trafficLights" type="checkbox">
        <span class="slider"></span>
      </label>
    </div>

    <!-- Statistics -->
    <div class="flex items-center justify-between">
      <span class="text-sm text-white/80">Statistics</span>
      <label class="switch">
        <input v-model="statistics" type="checkbox">
        <span class="slider"></span>
      </label>
    </div>
  </section>
</template>

<style scoped>
  /* The switch - the box around the slider */
  .switch {
    font-size: 14px;
    position: relative;
    display: inline-block;
    width: 3.5em;
    height: 2em;
  }

  /* Hide default HTML checkbox */
  .switch input {
    opacity: 0;
    width: 0;
    height: 0;
  }

  /* The slider */
  .slider {
    position: absolute;
    cursor: pointer;
    inset: 0;
    border: 2px solid #414141;
    border-radius: 50px;
    transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
  }

  .slider:before {
    position: absolute;
    content: "";
    height: 1.4em;
    width: 1.4em;
    left: 0.2em;
    bottom: 0.2em;
    background-color: white;
    border-radius: inherit;
    transition: all 0.4s cubic-bezier(0.23, 1, 0.320, 1);
  }

  .switch input:checked + .slider {
    box-shadow: 0 0 20px rgba(9, 241, 164, 0.8);
    border: 2px solid #09f13f;
  }

  .switch input:checked + .slider:before {
    transform: translateX(1.5em);
  }
</style>
