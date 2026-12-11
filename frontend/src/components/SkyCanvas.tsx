import { useEffect, useRef } from "react";
import { analogSound } from "../audio/analogSound";
import { LayerConfig, StepScoreView } from "../types";

export type ClimbEmotion = "neutral" | "steady" | "surge" | "burn" | "urgent";

interface Props {
  altitudeKm: number;
  maxAltitudeKm?: number;
  layers: LayerConfig[];
  emotion?: ClimbEmotion;
  steps?: StepScoreView[];
}

interface Star {
  x: number;
  y: number;
  radius: number;
  twinkleOffset: number;
  depth: number;
  hue: string;
}

interface Cloud {
  x: number;
  yKm: number;
  width: number;
  height: number;
  speed: number;
  opacity: number;
}

interface Streak {
  x: number;
  y: number;
  len: number;
  speed: number;
}

interface Milestone {
  km: number;
  text: string;
  side: "left" | "right";
}

interface ColorStop {
  km: number;
  top: [number, number, number];
  mid: [number, number, number];
  bottom: [number, number, number];
}

const SKY_STOPS: ColorStop[] = [
  { km: 0, top: [14, 116, 214], mid: [56, 189, 248], bottom: [253, 230, 138] },
  { km: 12, top: [29, 78, 216], mid: [37, 99, 235], bottom: [6, 182, 212] },
  { km: 35, top: [67, 56, 202], mid: [49, 46, 129], bottom: [14, 165, 233] },
  { km: 55, top: [88, 28, 135], mid: [190, 24, 93], bottom: [249, 115, 22] },
  { km: 80, top: [15, 23, 62], mid: [76, 29, 149], bottom: [16, 185, 129] },
  { km: 105, top: [2, 4, 16], mid: [12, 18, 48], bottom: [6, 78, 129] },
];

const MILESTONES: Milestone[] = [
  { km: 2.5, text: "cumulus clouds form here — 2,500m", side: "right" },
  { km: 8.849, text: "Mt. Everest summit — 8,849m", side: "left" },
  { km: 11.0, text: "commercial airliners cruise here", side: "right" },
  { km: 20.0, text: "Armstrong limit: water boils at 37°C", side: "left" },
  { km: 38.969, text: "Baumgartner stratospheric jump — 38,969m", side: "right" },
  { km: 60.0, text: "meteors begin to burn up here", side: "left" },
  { km: 80.0, text: "sky turns permanently black", side: "right" },
  { km: 100.0, text: "aerodynamics fail · orbit begins", side: "left" },
  { km: 112.0, text: "silent aurora curtains dance here", side: "right" },
];

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function lerpRgb(c1: [number, number, number], c2: [number, number, number], t: number): string {
  const r = Math.round(lerp(c1[0], c2[0], t));
  const g = Math.round(lerp(c1[1], c2[1], t));
  const b = Math.round(lerp(c1[2], c2[2], t));
  return `rgb(${r}, ${g}, ${b})`;
}

function sampleSkyColors(altKm: number): { top: string; mid: string; bottom: string } {
  if (altKm <= SKY_STOPS[0].km) {
    return {
      top: `rgb(${SKY_STOPS[0].top.join(",")})`,
      mid: `rgb(${SKY_STOPS[0].mid.join(",")})`,
      bottom: `rgb(${SKY_STOPS[0].bottom.join(",")})`,
    };
  }
  for (let i = 0; i < SKY_STOPS.length - 1; i++) {
    const a = SKY_STOPS[i];
    const b = SKY_STOPS[i + 1];
    if (altKm <= b.km) {
      const t = (altKm - a.km) / Math.max(0.001, b.km - a.km);
      return {
        top: lerpRgb(a.top, b.top, t),
        mid: lerpRgb(a.mid, b.mid, t),
        bottom: lerpRgb(a.bottom, b.bottom, t),
      };
    }
  }
  const last = SKY_STOPS[SKY_STOPS.length - 1];
  return {
    top: `rgb(${last.top.join(",")})`,
    mid: `rgb(${last.mid.join(",")})`,
    bottom: `rgb(${last.bottom.join(",")})`,
  };
}

function seededRandom(seed: number): () => number {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

function drawFarmLandscape(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  groundTopY: number,
  tSec: number
): void {
  if (groundTopY > height + 260) return;

  ctx.save();
  ctx.fillStyle = "#15803d";
  ctx.beginPath();
  ctx.moveTo(0, groundTopY + 18);
  for (let x = 0; x <= width; x += 60) {
    const wave = Math.sin(x * 0.0045 + 0.5) * 18 + Math.cos(x * 0.011) * 8;
    ctx.lineTo(x, groundTopY + wave);
  }
  ctx.lineTo(width, height + 260);
  ctx.lineTo(0, height + 260);
  ctx.closePath();
  ctx.fill();

  const hillGrad = ctx.createLinearGradient(0, groundTopY, 0, groundTopY + 220);
  hillGrad.addColorStop(0, "#22c55e");
  hillGrad.addColorStop(0.45, "#16a34a");
  hillGrad.addColorStop(1, "#14532d");
  ctx.fillStyle = hillGrad;
  ctx.beginPath();
  ctx.moveTo(0, groundTopY + 34);
  for (let x = 0; x <= width; x += 48) {
    const wave = Math.sin(x * 0.006 + 2.1) * 14;
    ctx.lineTo(x, groundTopY + 32 + wave);
  }
  ctx.lineTo(width, height + 260);
  ctx.lineTo(0, height + 260);
  ctx.closePath();
  ctx.fill();

  ctx.fillStyle = "rgba(234, 179, 8, 0.55)";
  ctx.beginPath();
  ctx.moveTo(width * 0.56, groundTopY + 46);
  ctx.quadraticCurveTo(width * 0.78, groundTopY + 26, width, groundTopY + 52);
  ctx.lineTo(width, groundTopY + 190);
  ctx.lineTo(width * 0.48, groundTopY + 190);
  ctx.closePath();
  ctx.fill();

  ctx.strokeStyle = "rgba(161, 98, 7, 0.45)";
  ctx.lineWidth = 2;
  for (let i = 0; i < 6; i++) {
    ctx.beginPath();
    ctx.moveTo(width * (0.55 + i * 0.06), groundTopY + 54 + i * 2);
    ctx.lineTo(width * (0.68 + i * 0.07), groundTopY + 185);
    ctx.stroke();
  }

  const barnX = Math.max(165, width * 0.24);
  const barnY = groundTopY + 28;
  ctx.fillStyle = "#e2e8f0";
  ctx.fillRect(barnX - 24, barnY - 40, 18, 42);
  ctx.fillStyle = "#94a3b8";
  ctx.beginPath();
  ctx.arc(barnX - 15, barnY - 40, 9, Math.PI, 0);
  ctx.fill();

  ctx.fillStyle = "#dc2626";
  ctx.fillRect(barnX, barnY - 26, 46, 28);
  ctx.fillStyle = "#7f1d1d";
  ctx.beginPath();
  ctx.moveTo(barnX - 4, barnY - 26);
  ctx.lineTo(barnX + 23, barnY - 45);
  ctx.lineTo(barnX + 50, barnY - 26);
  ctx.closePath();
  ctx.fill();

  ctx.strokeStyle = "#fef2f2";
  ctx.lineWidth = 1.6;
  ctx.strokeRect(barnX + 14, barnY - 17, 18, 18);
  ctx.beginPath();
  ctx.moveTo(barnX + 14, barnY - 17);
  ctx.lineTo(barnX + 32, barnY + 1);
  ctx.moveTo(barnX + 32, barnY - 17);
  ctx.lineTo(barnX + 14, barnY + 1);
  ctx.stroke();

  const millX = width * 0.78;
  const millY = groundTopY + 34;
  ctx.strokeStyle = "#e2e8f0";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(millX - 7, millY + 12);
  ctx.lineTo(millX, millY - 38);
  ctx.lineTo(millX + 7, millY + 12);
  ctx.stroke();

  ctx.save();
  ctx.translate(millX, millY - 38);
  ctx.rotate(tSec * 1.15);
  ctx.strokeStyle = "#f8fafc";
  ctx.lineWidth = 2;
  for (let b = 0; b < 4; b++) {
    ctx.rotate(Math.PI / 2);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(0, -18);
    ctx.stroke();
  }
  ctx.restore();

  const fenceY = groundTopY + 62;
  ctx.strokeStyle = "rgba(254, 243, 199, 0.55)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(0, fenceY);
  ctx.lineTo(width, fenceY);
  ctx.moveTo(0, fenceY + 9);
  ctx.lineTo(width, fenceY + 9);
  ctx.stroke();
  for (let fx = 30; fx < width; fx += 44) {
    ctx.beginPath();
    ctx.moveTo(fx, fenceY - 5);
    ctx.lineTo(fx, fenceY + 17);
    ctx.stroke();
  }
  ctx.restore();
}

function drawEnvironmentalSilhouettes(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  alt: number,
  pxPerKm: number,
  tSec: number
): void {
  const craftFocusY = height * 0.72;

  // Bird flock near 1.8 km
  const birdY = craftFocusY - (1.8 - alt) * pxPerKm;
  if (birdY > -60 && birdY < height + 60) {
    ctx.save();
    ctx.strokeStyle = "rgba(15, 23, 42, 0.55)";
    ctx.lineWidth = 1.6;
    for (let i = 0; i < 5; i++) {
      const bx = ((width * 0.25 + tSec * 22 + i * 24) % (width + 80)) - 40;
      const by = birdY + Math.sin(tSec * 5 + i) * 4 + (i % 2) * 8;
      ctx.beginPath();
      ctx.moveTo(bx - 6, by + 2);
      ctx.quadraticCurveTo(bx - 2, by - 4, bx, by);
      ctx.quadraticCurveTo(bx + 2, by - 4, bx + 6, by + 2);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Hot-air balloon near 4.2 km
  const balloonY = craftFocusY - (4.2 - alt) * pxPerKm;
  if (balloonY > -80 && balloonY < height + 80) {
    const bx = width * 0.76 + Math.sin(tSec * 0.4) * 14;
    ctx.save();
    ctx.fillStyle = "rgba(244, 63, 94, 0.72)";
    ctx.beginPath();
    ctx.arc(bx, balloonY, 13, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(15, 23, 42, 0.7)";
    ctx.fillRect(bx - 4, balloonY + 16, 8, 6);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.4)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(bx - 6, balloonY + 10);
    ctx.lineTo(bx - 3, balloonY + 16);
    ctx.moveTo(bx + 6, balloonY + 10);
    ctx.lineTo(bx + 3, balloonY + 16);
    ctx.stroke();
    ctx.restore();
  }

  // Airliner + contrail near 11 km
  const jetY = craftFocusY - (11.0 - alt) * pxPerKm;
  if (jetY > -60 && jetY < height + 60) {
    const jx = ((tSec * 38) % (width + 240)) - 120;
    ctx.save();
    ctx.strokeStyle = "rgba(255, 255, 255, 0.45)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(jx - 110, jetY);
    ctx.lineTo(jx, jetY);
    ctx.stroke();
    ctx.fillStyle = "rgba(226, 232, 240, 0.85)";
    ctx.beginPath();
    ctx.moveTo(jx + 10, jetY);
    ctx.lineTo(jx - 4, jetY - 4);
    ctx.lineTo(jx - 4, jetY + 4);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  // Weather balloon near 32 km
  const wbY = craftFocusY - (32.0 - alt) * pxPerKm;
  if (wbY > -60 && wbY < height + 60) {
    const wx = width * 0.28 + Math.cos(tSec * 0.3) * 10;
    ctx.save();
    ctx.fillStyle = "rgba(226, 232, 240, 0.55)";
    ctx.beginPath();
    ctx.arc(wx, wbY, 8, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "rgba(226, 232, 240, 0.45)";
    ctx.beginPath();
    ctx.moveTo(wx, wbY + 8);
    ctx.lineTo(wx, wbY + 22);
    ctx.stroke();
    ctx.fillRect(wx - 3, wbY + 22, 6, 4);
    ctx.restore();
  }

  // Mesosphere meteor streaks (55 - 75 km)
  if (alt > 46 && alt < 86) {
    const mx = ((tSec * 190) % (width + 300)) - 150;
    const my = height * 0.25 + ((Math.floor(tSec * 0.6) * 73) % (height * 0.45));
    ctx.save();
    ctx.strokeStyle = "rgba(253, 186, 116, 0.65)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(mx, my);
    ctx.lineTo(mx - 42, my - 18);
    ctx.stroke();
    ctx.restore();
  }

  // Orbital satellite near 108 km
  const satY = craftFocusY - (108.0 - alt) * pxPerKm;
  if (satY > -60 && satY < height + 60) {
    const sx = width * 0.72 + Math.sin(tSec * 0.25) * 32;
    ctx.save();
    ctx.fillStyle = "rgba(125, 211, 252, 0.75)";
    ctx.fillRect(sx - 18, satY - 3, 12, 6);
    ctx.fillRect(sx + 6, satY - 3, 12, 6);
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(sx - 4, satY - 4, 8, 8);
    ctx.restore();
  }
}

export function SkyCanvas({
  altitudeKm,
  maxAltitudeKm = 120,
  layers,
  emotion = "neutral",
  steps = [],
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const targetAltRef = useRef(Math.min(maxAltitudeKm, Math.max(0, altitudeKm)));
  const currentAltRef = useRef(Math.min(maxAltitudeKm, Math.max(0, altitudeKm)));
  const maxAltRef = useRef(maxAltitudeKm);
  const layersRef = useRef(layers);
  const emotionRef = useRef<ClimbEmotion>(emotion);
  const stepsRef = useRef<StepScoreView[]>(steps);

  useEffect(() => {
    maxAltRef.current = maxAltitudeKm;
    targetAltRef.current = Math.min(maxAltitudeKm, Math.max(0, altitudeKm));
  }, [altitudeKm, maxAltitudeKm]);

  useEffect(() => {
    layersRef.current = layers;
  }, [layers]);

  useEffect(() => {
    emotionRef.current = emotion;
  }, [emotion]);

  useEffect(() => {
    stepsRef.current = steps;
  }, [steps]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const rand = seededRandom(42010);
    const starHues = ["#f8fafc", "#bae6fd", "#fde68a", "#e9d5ff"];
    const stars: Star[] = Array.from({ length: 220 }, (_, i) => ({
      x: rand(),
      y: rand(),
      radius: 0.7 + rand() * 1.9,
      twinkleOffset: rand() * Math.PI * 2,
      depth: 0.35 + rand() * 0.95,
      hue: starHues[i % starHues.length],
    }));

    const clouds: Cloud[] = Array.from({ length: 22 }, (_, idx) => ({
      x: rand(),
      yKm: 1.0 + (idx / 22) * 18.0,
      width: 150 + rand() * 230,
      height: 28 + rand() * 36,
      speed: 0.005 + rand() * 0.01,
      opacity: 0.22 + rand() * 0.28,
    }));

    const streaks: Streak[] = Array.from({ length: 34 }, () => ({
      x: rand(),
      y: rand(),
      len: 35 + rand() * 85,
      speed: 0.7 + rand() * 1.4,
    }));

    const pxPerKm = 26;
    let rafId = 0;
    let width = window.innerWidth;
    let height = window.innerHeight;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    let lastTimeMs = performance.now();

    const render = (timeMs: number) => {
      const tSec = timeMs * 0.001;
      const dt = Math.min(0.05, Math.max(0.001, (timeMs - lastTimeMs) * 0.001));
      lastTimeMs = timeMs;

      const diff = targetAltRef.current - currentAltRef.current;
      const absDiff = Math.abs(diff);
      let velocity = 0;
      if (absDiff > 0.015) {
        const speedKmPerSec = Math.min(5.5, Math.max(0.75, absDiff * 1.35));
        currentAltRef.current += Math.sign(diff) * Math.min(absDiff, speedKmPerSec * dt);
        velocity = speedKmPerSec;
      } else {
        currentAltRef.current = targetAltRef.current;
      }
      const alt = Math.min(maxAltRef.current, Math.max(0, currentAltRef.current));
      analogSound.updateAltitudeAtmosphere(alt);

      // 1. Vivid multi-stop atmospheric sky gradient
      const { top, mid, bottom } = sampleSkyColors(alt);
      const grad = ctx.createLinearGradient(0, 0, 0, height);
      grad.addColorStop(0, top);
      grad.addColorStop(0.55, mid);
      grad.addColorStop(1, bottom);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, width, height);

      // 2. Diagonal volumetric sunbeams / god-rays in lower atmosphere (Krillion-inspired)
      if (alt < 34) {
        const rayAlpha = Math.max(0, (1 - alt / 34) * 0.11);
        ctx.save();
        for (let r = 0; r < 4; r++) {
          const rx = width * (0.18 + r * 0.22);
          ctx.fillStyle = `rgba(254, 249, 195, ${rayAlpha.toFixed(3)})`;
          ctx.beginPath();
          ctx.moveTo(rx, 0);
          ctx.lineTo(rx + 90, 0);
          ctx.lineTo(rx - 140, height);
          ctx.lineTo(rx - 250, height);
          ctx.closePath();
          ctx.fill();
        }
        ctx.restore();
      }

      // 3. Stars (fade in above 12 km)
      const starAlpha = Math.max(0, Math.min(1, (alt - 12) / 40));
      if (starAlpha > 0.01) {
        for (const s of stars) {
          const twinkle = 0.6 + 0.4 * Math.sin(tSec * 2.1 + s.twinkleOffset);
          const scrollPx = alt * pxPerKm * 0.36 * s.depth;
          const sy = ((s.y * height + scrollPx) % height + height) % height;
          const sx = s.x * width;
          ctx.globalAlpha = starAlpha * twinkle * 0.95;
          ctx.fillStyle = s.hue;
          ctx.beginPath();
          ctx.arc(sx, sy, s.radius, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.globalAlpha = 1;
      }

      // 4. Vivid Aurora Curtains
      const auroraIntensity = Math.max(0, 1 - Math.abs(alt - 86) / 36);
      if (auroraIntensity > 0.02) {
        const auroraY = height * 0.35 + (alt - 86) * 7;
        const aurGrad = ctx.createRadialGradient(
          width * (0.5 + 0.1 * Math.sin(tSec * 0.35)),
          auroraY,
          30,
          width * 0.5,
          auroraY,
          Math.max(width, height) * 0.65
        );
        aurGrad.addColorStop(0, `rgba(16, 185, 129, ${(0.32 * auroraIntensity).toFixed(3)})`);
        aurGrad.addColorStop(0.45, `rgba(168, 85, 247, ${(0.22 * auroraIntensity).toFixed(3)})`);
        aurGrad.addColorStop(1, "rgba(0, 0, 0, 0)");
        ctx.fillStyle = aurGrad;
        ctx.fillRect(0, 0, width, height);
      }

      // 5. Curved glowing Earth limb far below in space
      if (alt > 35) {
        const horizonFactor = Math.min(1, (alt - 35) / 65);
        const curveY = height + 420 - (alt - 35) * 2.2;
        const earthGrad = ctx.createRadialGradient(
          width * 0.5,
          curveY + 340,
          240,
          width * 0.5,
          curveY + 340,
          width * 0.9
        );
        earthGrad.addColorStop(0, `rgba(34, 211, 238, ${(0.38 * horizonFactor).toFixed(3)})`);
        earthGrad.addColorStop(0.5, `rgba(59, 130, 246, ${(0.16 * horizonFactor).toFixed(3)})`);
        earthGrad.addColorStop(1, "rgba(0, 0, 0, 0)");
        ctx.fillStyle = earthGrad;
        ctx.fillRect(0, 0, width, height);
      }

      // 6. Farmland ground at 0m that drops away downward as you climb
      const groundTopY = height * 0.8 + alt * pxPerKm;
      drawFarmLandscape(ctx, width, height, groundTopY, tSec);

      // 7. Clouds
      for (const c of clouds) {
        const screenY = height * 0.6 - (c.yKm - alt) * pxPerKm;
        if (screenY < -110 || screenY > height + 110) continue;
        const cx = ((c.x + tSec * c.speed) % 1.25 - 0.125) * width;
        ctx.fillStyle = `rgba(255, 255, 255, ${c.opacity})`;
        ctx.beginPath();
        ctx.ellipse(cx, screenY, c.width * 0.5, c.height * 0.5, 0, 0, Math.PI * 2);
        ctx.ellipse(cx - c.width * 0.22, screenY + 7, c.width * 0.34, c.height * 0.44, 0, 0, Math.PI * 2);
        ctx.ellipse(cx + c.width * 0.22, screenY + 5, c.width * 0.3, c.height * 0.4, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      // 8. Altitude-specific environmental silhouettes (birds, balloon, jet, weather balloon, meteors, satellite)
      drawEnvironmentalSilhouettes(ctx, width, height, alt, pxPerKm, tSec);

      // 9. Kinetic vertical airflow streaks when ascending
      const speedFactor = Math.min(1, velocity / 4.5);
      const streakAlpha = 0.08 + speedFactor * 0.38;
      ctx.strokeStyle =
        emotionRef.current === "burn"
          ? `rgba(251, 146, 60, ${streakAlpha.toFixed(3)})`
          : `rgba(224, 242, 254, ${streakAlpha.toFixed(3)})`;
      ctx.lineWidth = 1.2;
      for (const st of streaks) {
        const movePx = (tSec * (50 + speedFactor * 620) * st.speed) % (height + 160);
        const sy = (st.y * height + movePx) % (height + 120) - 60;
        const sx = st.x * width;
        const length = st.len * (0.45 + speedFactor * 1.4);
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.lineTo(sx, sy + length);
        ctx.stroke();
      }

      // 10. Real-world aerospace milestone edge annotations + layer threshold lines
      const craftFocusY = height * 0.72;
      ctx.save();
      ctx.font = '400 11px "Space Mono", ui-monospace, monospace';
      for (const ms of MILESTONES) {
        const my = craftFocusY - (ms.km - alt) * pxPerKm;
        if (my < 45 || my > height - 25) continue;
        ctx.strokeStyle = "rgba(255, 255, 255, 0.25)";
        ctx.fillStyle = "rgba(241, 245, 249, 0.62)";
        ctx.lineWidth = 1;
        ctx.setLineDash([]);
        if (ms.side === "left") {
          ctx.textAlign = "left";
          ctx.beginPath();
          ctx.moveTo(138, my);
          ctx.lineTo(156, my);
          ctx.stroke();
          ctx.fillText(ms.text, 162, my + 4);
        } else {
          ctx.textAlign = "right";
          ctx.beginPath();
          ctx.moveTo(width - 28, my);
          ctx.lineTo(width - 10, my);
          ctx.stroke();
          ctx.fillText(ms.text, width - 34, my + 4);
        }
      }

      ctx.font = '700 11px "Space Mono", ui-monospace, monospace';
      ctx.textAlign = "right";
      ctx.textBaseline = "bottom";

      const markers = [
        ...layersRef.current
          .filter((l) => l.min_km > 0)
          .map((l) => ({
            km: l.min_km,
            label: `${l.emoji} ${l.name.toUpperCase()} · ${(l.min_km * 1000).toLocaleString()}M`,
            isCap: false,
          })),
        {
          km: maxAltRef.current,
          label: `TOP OF SCALE · ${(maxAltRef.current * 1000).toLocaleString()}M`,
          isCap: true,
        },
      ];

      for (const m of markers) {
        const lineY = craftFocusY - (m.km - alt) * pxPerKm;
        if (lineY < -40 || lineY > height + 40) continue;

        const isKarman = m.km >= 100 && !m.isCap;
        ctx.strokeStyle = m.isCap
          ? "rgba(252, 165, 165, 0.65)"
          : isKarman
            ? "rgba(253, 224, 71, 0.68)"
            : "rgba(56, 189, 248, 0.38)";
        ctx.setLineDash(m.isCap ? [10, 4] : [6, 5]);
        ctx.lineWidth = m.isCap || isKarman ? 1.8 : 1.2;
        ctx.beginPath();
        ctx.moveTo(134, lineY);
        ctx.lineTo(width - 14, lineY);
        ctx.stroke();

        ctx.fillStyle = m.isCap
          ? "rgba(254, 202, 202, 0.92)"
          : isKarman
            ? "rgba(254, 240, 138, 0.95)"
            : "rgba(125, 211, 252, 0.88)";
        ctx.fillText(m.label, width - 22, lineY - 5);
      }
      ctx.restore();

      // 11. Glowing Ascent Capsule + Dotted Breadcrumb Trail + Word Stamps (Krillion-inspired)
      const craftX = width > 720 ? width * 0.5 + 48 : width * 0.5 + 16;
      const craftY = craftFocusY + Math.sin(tSec * 2.4) * 3;

      const emo = emotionRef.current;
      let glowRgb = "56, 189, 248";
      if (emo === "surge") glowRgb = "52, 211, 153";
      else if (emo === "burn") glowRgb = "249, 115, 22";
      else if (emo === "urgent") glowRgb = "239, 68, 68";

      // Dotted exhaust / vapor trail below craft
      ctx.save();
      for (let d = 1; d <= 14; d++) {
        const dotY = craftY + 14 + d * 15 + ((tSec * 45) % 15);
        if (dotY > height) break;
        const dotAlpha = Math.max(0.05, 0.42 - d * 0.028);
        const dotR = Math.max(1.2, 4.4 - d * 0.22);
        ctx.fillStyle = `rgba(${glowRgb}, ${dotAlpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(craftX + Math.sin(d * 0.7 + tSec * 3) * 2.5, dotY, dotR, 0, Math.PI * 2);
        ctx.fill();
      }

      // Word breadcrumb pills anchored at the altitude where each step landed
      ctx.font = '700 12px "Space Mono", ui-monospace, monospace';
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const st of stepsRef.current) {
        if (st.timed_out || !st.normalized_answer) continue;
        const wordY = craftFocusY - (st.cumulative_altitude_km - alt) * pxPerKm;
        if (wordY < craftY + 26 || wordY > height + 30) continue;
        const label = `"${st.normalized_answer.toUpperCase()}" ▲`;
        const boxW = Math.max(90, ctx.measureText(label).width + 24);
        const boxH = 26;
        ctx.fillStyle = "rgba(6, 12, 26, 0.72)";
        ctx.strokeStyle = st.burned_up
          ? "rgba(251, 146, 60, 0.65)"
          : "rgba(56, 189, 248, 0.45)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(craftX - boxW * 0.5, wordY - boxH * 0.5, boxW, boxH, 5);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = st.burned_up ? "#fdba74" : "#f43f5e";
        ctx.fillText(label, craftX, wordY + 0.5);
      }

      // Soft radial glow behind ascent capsule
      const halo = ctx.createRadialGradient(craftX, craftY, 2, craftX, craftY, 34);
      halo.addColorStop(0, `rgba(${glowRgb}, 0.55)`);
      halo.addColorStop(1, `rgba(${glowRgb}, 0)`);
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(craftX, craftY, 34, 0, Math.PI * 2);
      ctx.fill();

      // Capsule body
      ctx.fillStyle = "#f43f5e";
      ctx.beginPath();
      ctx.moveTo(craftX, craftY - 12);
      ctx.lineTo(craftX + 7, craftY + 6);
      ctx.lineTo(craftX, craftY + 3);
      ctx.lineTo(craftX - 7, craftY + 6);
      ctx.closePath();
      ctx.fill();

      // Cockpit highlight
      ctx.fillStyle = "#fef08a";
      ctx.beginPath();
      ctx.arc(craftX, craftY - 3, 2.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      // 12. Subtle emotion screen-edge tint
      if (emo !== "neutral") {
        let tint = "rgba(56, 189, 248, 0.05)";
        if (emo === "surge") tint = "rgba(16, 185, 129, 0.12)";
        else if (emo === "steady") tint = "rgba(56, 189, 248, 0.08)";
        else if (emo === "burn") tint = "rgba(239, 68, 68, 0.18)";
        else if (emo === "urgent") {
          const pulse = 0.1 + 0.09 * Math.sin(tSec * 8);
          tint = `rgba(239, 68, 68, ${pulse.toFixed(3)})`;
        }
        ctx.fillStyle = tint;
        ctx.fillRect(0, 0, width, height);
      }

      rafId = requestAnimationFrame(render);
    };

    rafId = requestAnimationFrame(render);
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={canvasRef} className="sky-canvas" aria-hidden="true" />;
}
