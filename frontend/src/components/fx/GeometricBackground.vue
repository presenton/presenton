<script setup lang="ts">
import { computed } from 'vue'
import { useTheme } from '@/composables/useTheme'

/**
 * Login/setup page background: flat geometric shapes (navy, sky, peach on cream) framing an empty centre for the
 * card, each on a slow loop (float, spin, drift, blink). Pure SVG + CSS, no assets; motion stops under
 * prefers-reduced-motion. The parent needs `relative isolate`.
 */
const { resolved } = useTheme()
const palette = computed(() =>
  resolved.value === 'light'
    ? { '--g-bg': '#f7f4f1', '--g-navy': '#1e3a6b', '--g-sky': '#74a8ea', '--g-peach': '#f9b08c' }
    : { '--g-bg': '#0d1626', '--g-navy': '#2a4c86', '--g-sky': '#4f84cc', '--g-peach': '#d98e6b' },
)

// One wave period is 40 wide; the path outruns its clip, so translating by one period loops seamlessly.
const wave = 'M0 0' + ' q10 -14 20 0 t20 0'.repeat(8)
</script>

<template>
  <div class="geo pointer-events-none absolute inset-0 -z-10 overflow-hidden" :style="palette" aria-hidden="true">
    <svg class="h-full w-full" viewBox="0 0 1500 1000" preserveAspectRatio="xMidYMid slice">
      <defs>
        <clipPath id="geo-wave"><rect x="0" y="-20" width="200" height="40" /></clipPath>
        <path id="geo-asterisk" d="M0 -36V36M-36 0H36M-25 -25L25 25M-25 25L25 -25" stroke-width="7" fill="none" />
      </defs>

      <rect width="1500" height="1000" fill="var(--g-bg)" />

      <!-- top-left: stacked squares + checker row -->
      <g class="breathe tl">
        <rect width="180" height="180" fill="var(--g-peach)" />
        <rect x="90" y="90" width="180" height="180" fill="var(--g-sky)" />
      </g>
      <rect v-for="i in 6" :key="`c${i}`" class="blink" :style="{ '--d': `${i * 0.4}s` }"
        :x="190 + i * 32" :y="i % 2 ? 210 : 242" width="32" height="32" fill="var(--g-navy)" />

      <!-- top-centre: half sun with a spinning asterisk, falling triangle -->
      <circle cx="560" cy="0" r="190" fill="var(--g-sky)" />
      <g transform="translate(560 70)"><use href="#geo-asterisk" class="spin" stroke="var(--g-bg)" /></g>
      <circle class="float" style="--d: -2s" cx="560" cy="200" r="46" fill="var(--g-peach)" />
      <path class="float-lg" d="M612 260H700L656 304Z" fill="var(--g-navy)" />

      <!-- top-right: blob with a ring, pill toggle, wave -->
      <path class="breathe tr" d="M1220 0H1500V330C1470 300 1480 230 1460 210C1440 185 1390 185 1360 175C1320 160 1310 120 1305 80C1300 35 1260 8 1220 0Z" fill="var(--g-sky)" />
      <circle class="float" style="--d: -1s" cx="1400" cy="95" r="58" fill="var(--g-navy)" />
      <circle class="float" style="--d: -1s" cx="1400" cy="95" r="22" fill="var(--g-peach)" />
      <rect x="880" y="120" width="230" height="72" rx="36" fill="var(--g-peach)" />
      <circle class="toggle" cx="1074" cy="156" r="36" fill="var(--g-navy)" />
      <g transform="translate(1100 300)" clip-path="url(#geo-wave)">
        <path class="drift" :d="wave" fill="none" stroke="var(--g-navy)" stroke-width="2.5" />
      </g>

      <!-- left: navy blob with a capsule and asterisk -->
      <path class="breathe bl" d="M0 420C45 430 30 500 60 540C90 580 200 570 230 640C260 720 300 760 380 780C440 800 450 920 520 1000H0Z" fill="var(--g-navy)" />
      <rect x="-40" y="430" width="320" height="150" rx="75" fill="var(--g-peach)" />
      <!-- toggle knob: slides along the pill, the asterisk rolls with it -->
      <g class="toggle-x">
        <circle cx="205" cy="505" r="75" fill="var(--g-sky)" />
        <g transform="translate(205 505)"><use href="#geo-asterisk" class="roll" stroke="var(--g-bg)" /></g>
      </g>
      <circle class="float-lg" style="--d: -3s" cx="350" cy="505" r="22" fill="none" stroke="var(--g-navy)" stroke-width="2.5" />
      <path class="nudge" d="M340 790H390A55 55 0 0 1 390 900H340Z" fill="var(--g-peach)" />

      <!-- bottom-centre: moon circle, dots -->
      <circle cx="1010" cy="780" r="105" fill="var(--g-navy)" />
      <path class="moon" d="M1010 720a60 60 0 0 0 0 120Z" fill="var(--g-peach)" />
      <circle class="float-lg" style="--d: -5s" cx="820" cy="780" r="40" fill="var(--g-sky)" />
      <circle v-for="i in 5" :key="`d${i}`" class="pulse" :style="{ '--d': `${i * 0.35}s` }"
        :cx="680 + i * 50" cy="940" r="6" fill="var(--g-navy)" />

      <!-- right: triangle row + bottom-right blocks -->
      <path v-for="i in 4" :key="`t${i}`" class="blink" :style="{ '--d': `${i * 0.5}s` }"
        :d="`M${1140 + i * 48} 520H${1188 + i * 48}V472Z`" :fill="i % 2 ? 'var(--g-peach)' : 'var(--g-navy)'" />
      <rect x="1360" y="640" width="140" height="200" fill="var(--g-peach)" />
      <path class="breathe br" d="M1500 760H1450C1420 760 1415 790 1415 810C1415 835 1395 845 1365 845C1340 845 1330 870 1330 890V1000H1500Z" fill="var(--g-navy)" />
      <g transform="translate(1430 920)"><use href="#geo-asterisk" class="spin" stroke="var(--g-bg)" /></g>
      <path class="chevron" d="M1120 1000L1240 880L1360 1000H1310L1240 930L1170 1000Z" fill="var(--g-sky)" />
    </svg>
  </div>
</template>

<style scoped>
.geo :where(path, rect, circle, use) {
  transform-box: fill-box;
  transform-origin: center;
}
.float { animation: geo-float 9s ease-in-out var(--d, 0s) infinite; }
.float-lg { animation: geo-float-lg 13s ease-in-out var(--d, 0s) infinite; }
.spin { animation: geo-spin 24s linear infinite; }
.drift { animation: geo-drift 3s linear infinite; }
.blink { animation: geo-blink 4s ease-in-out var(--d, 0s) infinite; }
.pulse { animation: geo-pulse 3s ease-in-out var(--d, 0s) infinite; }
.toggle { animation: geo-toggle 7s cubic-bezier(0.65, 0, 0.35, 1) infinite; }
.toggle-x { animation: geo-toggle-x 8s cubic-bezier(0.65, 0, 0.35, 1) -4s infinite; }
.roll { animation: geo-roll 8s cubic-bezier(0.65, 0, 0.35, 1) -4s infinite; }
.moon { transform-origin: 100% 50%; animation: geo-moon 10s ease-in-out infinite; }
.nudge { animation: geo-nudge 8s ease-in-out infinite; }
.chevron { animation: geo-chevron 6s ease-in-out infinite; }
.breathe { animation: geo-breathe 16s ease-in-out infinite; }
.tl { transform-box: fill-box; transform-origin: 0 0; }
.tr { transform-origin: 100% 0; }
.bl { transform-origin: 0 100%; }
.br { transform-origin: 100% 100%; }

@keyframes geo-float { 50% { transform: translateY(-12px); } }
@keyframes geo-float-lg {
  33% { transform: translate(10px, -14px); }
  66% { transform: translate(-8px, 8px); }
}
@keyframes geo-spin { to { transform: rotate(360deg); } }
@keyframes geo-drift { to { transform: translateX(-40px); } }
@keyframes geo-blink { 0%, 60%, 100% { opacity: 1; } 75% { opacity: 0.15; } }
@keyframes geo-pulse { 50% { transform: scale(1.6); } }
@keyframes geo-toggle {
  0%, 35%, 100% { transform: translateX(0); }
  50%, 85% { transform: translateX(-158px); }
}
@keyframes geo-toggle-x {
  0%, 35%, 100% { transform: translateX(0); }
  50%, 85% { transform: translateX(-120px); }
}
@keyframes geo-roll {
  0%, 35%, 100% { transform: rotate(0deg); }
  50%, 85% { transform: rotate(-92deg); }
}
@keyframes geo-moon { 50% { transform: scaleX(-1); } }
@keyframes geo-nudge { 50% { transform: translateX(-14px); } }
@keyframes geo-chevron { 50% { transform: translateY(-18px); } }
@keyframes geo-breathe { 50% { transform: scale(1.05); } }

@media (prefers-reduced-motion: reduce) {
  .geo * { animation: none !important; }
}
</style>
