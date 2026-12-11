import { useEffect, useRef, useState } from "react";
import { analogSound } from "../audio/analogSound";
import { LayerConfig } from "../types";

interface Props {
  altitudeKm: number;
  maxAltitudeKm: number;
  layers: LayerConfig[];
  lastStepRarity?: number;
  lastStepGainKm?: number;
  onDisplayAltitudeChange?: (altMeters: number) => void;
}

function tickStepKmForRarity(rarity: number): number {
  if (rarity >= 0.68) return 0.4;   // Rare find: 400m per tooth -> lots of crisp ticks
  if (rarity >= 0.35) return 0.65;  // Medium find: 650m per tooth
  return 1.0;                       // Common find: 1,000m per tooth -> few sparse ticks
}

export function AltitudeRuler({
  altitudeKm,
  maxAltitudeKm,
  layers,
  lastStepRarity = 0.35,
  lastStepGainKm = 8.0,
  onDisplayAltitudeChange,
}: Props) {
  const clampedTarget = Math.min(maxAltitudeKm, Math.max(0, altitudeKm));
  const targetRef = useRef(clampedTarget);
  const currentRef = useRef(clampedTarget);
  const rarityRef = useRef(lastStepRarity);
  const gainRef = useRef(lastStepGainKm);
  const lastTickIndexRef = useRef(
    Math.floor(clampedTarget / tickStepKmForRarity(lastStepRarity))
  );
  const lastLayerNameRef = useRef<string | null>(null);
  const scrubTimeoutRef = useRef<number | null>(null);
  const [displayAlt, setDisplayAlt] = useState(clampedTarget);
  const [needlePulse, setNeedlePulse] = useState(false);
  const [viewportHeight, setViewportHeight] = useState(() =>
    typeof window !== "undefined" ? window.innerHeight : 800
  );

  useEffect(() => {
    const onResize = () => setViewportHeight(window.innerHeight);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    rarityRef.current = lastStepRarity;
    gainRef.current = lastStepGainKm;
    lastTickIndexRef.current = Math.floor(
      currentRef.current / tickStepKmForRarity(lastStepRarity)
    );
  }, [lastStepRarity, lastStepGainKm]);

  useEffect(() => {
    targetRef.current = Math.min(maxAltitudeKm, Math.max(0, altitudeKm));
  }, [altitudeKm, maxAltitudeKm]);

  useEffect(() => {
    let rafId = 0;

    const resolveLayerName = (alt: number): string => {
      const sorted = [...layers].sort((a, b) => a.min_km - b.min_km);
      let name = sorted[0]?.name ?? "Troposphere";
      for (const l of sorted) {
        if (alt >= l.min_km) name = l.name;
      }
      return name;
    };

    if (lastLayerNameRef.current === null) {
      lastLayerNameRef.current = resolveLayerName(currentRef.current);
    }

    let lastTimeMs = performance.now();

    const tick = (nowMs: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (nowMs - lastTimeMs) * 0.001));
      lastTimeMs = nowMs;

      const diff = targetRef.current - currentRef.current;
      const absDiff = Math.abs(diff);
      if (absDiff > 0.015) {
        // Rarer finds wind smoothly faster at peak while keeping every watch-dial tooth audible
        const maxSpeed = rarityRef.current >= 0.68 ? 6.5 : 4.5;
        const speedKmPerSec = Math.min(maxSpeed, Math.max(0.75, absDiff * 1.35));
        const step = Math.sign(diff) * Math.min(absDiff, speedKmPerSec * dt);
        currentRef.current += step;

        const stepKm = tickStepKmForRarity(rarityRef.current);
        const tickIdx = Math.floor(currentRef.current / stepKm);
        if (tickIdx !== lastTickIndexRef.current) {
          lastTickIndexRef.current = tickIdx;
          // Sound intensity scales directly with height increase (soft for +3 km, punchy for +20 km)
          const gainNorm = Math.min(1, Math.max(0.22, gainRef.current / 20.0));
          analogSound.playDialTick(currentRef.current / Math.max(1, maxAltitudeKm), gainNorm);
          setNeedlePulse(true);
          window.setTimeout(() => setNeedlePulse(false), 85);
        }

        const layerNow = resolveLayerName(currentRef.current);
        if (lastLayerNameRef.current && layerNow !== lastLayerNameRef.current) {
          lastLayerNameRef.current = layerNow;
          analogSound.playLayerChime();
        }

        setDisplayAlt(currentRef.current);
        onDisplayAltitudeChange?.(Math.round(currentRef.current * 1000));
      } else if (currentRef.current !== targetRef.current) {
        currentRef.current = targetRef.current;
        setDisplayAlt(currentRef.current);
        onDisplayAltitudeChange?.(Math.round(currentRef.current * 1000));
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [layers, maxAltitudeKm, onDisplayAltitudeChange]);

  const handleWheel = (e: React.WheelEvent) => {
    analogSound.unlock();
    const step = e.deltaY < 0 ? 2.5 : -2.5;
    targetRef.current = Math.min(maxAltitudeKm, Math.max(0, targetRef.current + step));
    if (scrubTimeoutRef.current !== null) {
      window.clearTimeout(scrubTimeoutRef.current);
    }
    scrubTimeoutRef.current = window.setTimeout(() => {
      targetRef.current = Math.min(maxAltitudeKm, Math.max(0, altitudeKm));
    }, 900);
  };

  // Stretch transparently across the full left side (100vh)
  const pxPerKm = 18;
  const tapeHeight = maxAltitudeKm * pxPerKm;
  const ratio = Math.min(1, Math.max(0, displayAlt / Math.max(1, maxAltitudeKm)));

  const pad = 34;
  const usableHeight = Math.max(200, viewportHeight - pad * 2);
  const needleY = viewportHeight - pad - ratio * usableHeight;
  const yOnTapeFromTop = (maxAltitudeKm - displayAlt) * pxPerKm;
  const tapeTopPx = needleY - yOnTapeFromTop;

  const ticks: number[] = [];
  for (let km = 0; km <= maxAltitudeKm; km += 1) {
    ticks.push(km);
  }

  const layerByMin = new Map<number, LayerConfig>();
  for (const l of layers) {
    layerByMin.set(Math.round(l.min_km), l);
  }

  const displayMeters = Math.round(displayAlt * 1000);

  return (
    <aside
      className="altitude-ruler"
      aria-label={`Altitude scale 0 to ${(maxAltitudeKm * 1000).toLocaleString()} meters`}
      onWheel={handleWheel}
      title="Scroll to turn the watch-dial scale"
    >
      <div className="ruler-viewport" style={{ height: `${viewportHeight}px` }}>
        <div
          className="ruler-tape"
          style={{
            height: `${tapeHeight}px`,
            transform: `translateY(${tapeTopPx}px)`,
          }}
        >
          {ticks.map((km) => {
            const topPx = (maxAltitudeKm - km) * pxPerKm;
            const isMajor = km % 10 === 0;
            const layerTag = layerByMin.get(km);
            const isTopCap = km === maxAltitudeKm;
            const isKarman = km === 100;
            const metersLabel = (km * 1000).toLocaleString();

            return (
              <div
                key={km}
                className={`ruler-tick ${isMajor ? "major" : "minor"} ${
                  isKarman ? "karman" : ""
                } ${isTopCap ? "top-cap" : ""}`}
                style={{ top: `${topPx}px` }}
              >
                <span className="tick-line" />
                {(isMajor || layerTag) && (
                  <span className="tick-label">
                    {metersLabel}m
                    {isTopCap
                      ? " MAX"
                      : layerTag && km > 0
                        ? ` ${layerTag.name.slice(0, 5).toUpperCase()}`
                        : ""}
                  </span>
                )}
              </div>
            );
          })}
        </div>

        {/* Transparent glowing mechanical reticle */}
        <div
          className={`ruler-needle ${needlePulse ? "pulse" : ""}`}
          style={{ top: `${needleY}px` }}
        >
          <span className="needle-arrow">▶</span>
          <span className="needle-readout">{displayMeters.toLocaleString()} m</span>
        </div>
      </div>
    </aside>
  );
}
