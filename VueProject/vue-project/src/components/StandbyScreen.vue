<style scoped>
  .absolute {
    position: absolute;
  }

  .standby {
    position: fixed;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
  }

  .content {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 22px;
    transform: translateY(-6px);
  }

  .inline-block {
    display: inline-block;
  }

  .loader {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.65em;
    margin: 0;
    animation: loaderPulse 1.2s ease-in-out infinite;
  }

  .loader svg {
    width: 96px;
    height: 96px;
  }

  .w-2 {
    width: 0.75em;
  }

  @keyframes loaderPulse {
    0%,
    100% {
      transform: scale(1);
      opacity: 0.9;
    }

    50% {
      transform: scale(1.06);
      opacity: 1;
    }
  }

  .dash {
    animation: dashArray 2s ease-in-out infinite, dashOffset 2s linear infinite;
  }

  .spin {
    animation: spinDashArray 2s ease-in-out infinite, spin 8s ease-in-out infinite,
      dashOffset 2s linear infinite;
    transform-origin: center;
  }

  @keyframes dashArray {
    0% {
      stroke-dasharray: 0 1 359 0;
    }

    50% {
      stroke-dasharray: 0 359 1 0;
    }

    100% {
      stroke-dasharray: 359 1 0 0;
    }
  }

  @keyframes spinDashArray {
    0% {
      stroke-dasharray: 270 90;
    }

    50% {
      stroke-dasharray: 0 360;
    }

    100% {
      stroke-dasharray: 270 90;
    }
  }

  @keyframes dashOffset {
    0% {
      stroke-dashoffset: 365;
    }

    100% {
      stroke-dashoffset: 5;
    }
  }

  @keyframes spin {
    0% {
      rotate: 0deg;
    }

    12.5%,
    25% {
      rotate: 270deg;
    }

    37.5%,
    50% {
      rotate: 540deg;
    }

    62.5%,
    75% {
      rotate: 810deg;
    }

    87.5%,
    100% {
      rotate: 1080deg;
    }
  }

  .cards {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 60px;
  }

  .card {
    position: relative;
    width: 28px;
    height: 44px;
    perspective: 700px;
    animation: flip 1.8s ease-in-out infinite;
  }

  .card:nth-child(2) {
    animation-delay: 0.18s;
  }
  .card:nth-child(3) {
    animation-delay: 0.36s;
  }
  .card:nth-child(4) {
    animation-delay: 0.54s;
  }

  .face {
    position: absolute;
    width: 100%;
    height: 100%;
    backface-visibility: hidden;
    border-radius: 6px;
  }

  .front {
    background: #da7b23;
  }

  .back {
    background: rgba(255, 255, 255, 0.35);
    transform: rotateY(180deg);
  }

  @keyframes flip {
    0%,
    100% {
      transform: rotateY(0deg);
    }
    50% {
      transform: rotateY(180deg);
    }
  }

  @media (max-width: 640px) {
    .loader svg {
      width: 80px;
      height: 80px;
    }
    .card {
      width: 24px;
      height: 38px;
    }
  }
</style>

<template>
  <div class="standby">
    <div class="content" aria-label="V2X standby">
      <div class="loader">
        <!-- V -->
        <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 64 64" class="inline-block">
          <path
            stroke="currentColor"
            stroke-linejoin="round"
            stroke-linecap="round"
            stroke-width="8"
            class="dash"
            pathLength="360"
            d="M 10 10 L 32 54 L 54 10"
          />
        </svg>

        <!-- 2 (ring + digit) -->
        <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 64 64" class="inline-block">
          <path
            stroke="currentColor"
            stroke-linejoin="round"
            stroke-linecap="round"
            stroke-width="10"
            opacity="0.35"
            d="M 32 32 m 0 -27 a 27 27 0 1 1 0 54 a 27 27 0 1 1 0 -54"
            class="spin"
            pathLength="360"
          />
          <path
            stroke="currentColor"
            stroke-linejoin="round"
            stroke-linecap="round"
            stroke-width="8"
            class="dash"
            pathLength="360"
            d="M 20 20 C 20 12 44 12 44 22 C 44 30 20 34 20 44 L 44 44"
          />
        </svg>

        <div class="w-2"></div>

        <!-- X -->
        <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 64 64" class="inline-block">
          <path
            stroke="currentColor"
            stroke-linejoin="round"
            stroke-linecap="round"
            stroke-width="8"
            class="dash"
            pathLength="360"
            d="M 16 16 L 48 48"
          />
          <path
            stroke="currentColor"
            stroke-linejoin="round"
            stroke-linecap="round"
            stroke-width="8"
            class="dash"
            pathLength="360"
            d="M 48 16 L 16 48"
          />
        </svg>
      </div>

      <!-- 翻页动画：显示在 V2X 下方 -->
      <div class="cards" aria-hidden="true">
        <div class="card">
          <div class="face front"></div>
          <div class="face back"></div>
        </div>
        <div class="card">
          <div class="face front"></div>
          <div class="face back"></div>
        </div>
        <div class="card">
          <div class="face front"></div>
          <div class="face back"></div>
        </div>
        <div class="card">
          <div class="face front"></div>
          <div class="face back"></div>
        </div>
      </div>
    </div>
  </div>
</template>
