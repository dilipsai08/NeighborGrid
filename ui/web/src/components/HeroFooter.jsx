import { useEffect, useRef } from 'react';

const WORD = 'NeighborGrid'.split('');

export default function HeroFooter() {
  const footerRef = useRef(null);
  const spotlightRef = useRef(null);
  const coordsRef = useRef(null);
  const charRefs = useRef([]);

  useEffect(() => {
    const heroFooter = footerRef.current;
    const heroSpotlight = spotlightRef.current;
    const heroChars = charRefs.current.filter(Boolean);
    const cursorCoords = coordsRef.current;
    if (!heroFooter || !heroSpotlight || !heroChars.length) return;

    let isHovering = false;
    let targetX = 0;
    let targetY = 0;
    let currentX = 0;
    let currentY = 0;
    let hoverStrength = 0;
    let rafId = null;
    const charState = heroChars.map(() => ({ y: 0, scale: 1 }));
    const sigma = 135;

    function tick() {
      const targetStrength = isHovering ? 1 : 0;
      hoverStrength += (targetStrength - hoverStrength) * 0.1;
      currentX += (targetX - currentX) * 0.14;
      currentY += (targetY - currentY) * 0.14;

      heroSpotlight.style.setProperty('--mx', `${currentX.toFixed(1)}px`);
      heroSpotlight.style.setProperty('--my', `${currentY.toFixed(1)}px`);
      heroSpotlight.style.opacity = hoverStrength.toFixed(3);

      const rect = heroFooter.getBoundingClientRect();
      let maxDelta = Math.abs(targetStrength - hoverStrength);

      heroChars.forEach((ch, idx) => {
        const cRect = ch.getBoundingClientRect();
        const cx = cRect.left + cRect.width / 2 - rect.left;
        const cy = cRect.top + cRect.height / 2 - rect.top;
        const dist = Math.hypot(currentX - cx, currentY - cy);
        const gaussian = Math.exp(-(dist * dist) / (2 * sigma * sigma)) * hoverStrength;
        const targetYOffset = -gaussian * 8;
        const targetScale = 1 + gaussian * 0.055;
        charState[idx].y += (targetYOffset - charState[idx].y) * 0.14;
        charState[idx].scale += (targetScale - charState[idx].scale) * 0.14;
        maxDelta = Math.max(maxDelta, Math.abs(targetYOffset - charState[idx].y));
        ch.style.transform = `translate3d(0, ${charState[idx].y.toFixed(2)}px, 0) scale(${charState[idx].scale.toFixed(4)})`;
      });

      if (isHovering || maxDelta > 0.002) {
        rafId = requestAnimationFrame(tick);
      } else {
        rafId = null;
      }
    }

    function startLoop() {
      if (!rafId) rafId = requestAnimationFrame(tick);
    }

    function onEnter(e) {
      const rect = heroFooter.getBoundingClientRect();
      targetX = e.clientX - rect.left;
      targetY = e.clientY - rect.top;
      if (hoverStrength < 0.01) {
        currentX = targetX;
        currentY = targetY;
      }
      isHovering = true;
      startLoop();
    }

    function onMove(e) {
      const rect = heroFooter.getBoundingClientRect();
      targetX = e.clientX - rect.left;
      targetY = e.clientY - rect.top;
      isHovering = true;
      if (cursorCoords) {
        const busIdx = Math.min(10, Math.max(1, Math.ceil((targetX / rect.width) * 10)));
        const puVal = (0.985 + (1 - targetY / rect.height) * 0.055).toFixed(3);
        cursorCoords.textContent = `BUS_${String(busIdx).padStart(2, '0')} · ${puVal} PU`;
      }
      startLoop();
    }

    function onLeave() {
      isHovering = false;
      if (cursorCoords) cursorCoords.textContent = 'BUS 01–10 · 0.95–1.05 PU';
      startLoop();
    }

    heroFooter.addEventListener('mouseenter', onEnter);
    heroFooter.addEventListener('mousemove', onMove);
    heroFooter.addEventListener('mouseleave', onLeave);

    return () => {
      heroFooter.removeEventListener('mouseenter', onEnter);
      heroFooter.removeEventListener('mousemove', onMove);
      heroFooter.removeEventListener('mouseleave', onLeave);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <footer className="bg-light-surface-container-lowest border-t border-light-outline-variant mt-xl">
      <div
        ref={footerRef}
        className="relative max-w-[1360px] mx-auto px-lg py-2xl overflow-hidden select-none cursor-crosshair"
      >
        <div
          ref={spotlightRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-0"
          style={{
            background:
              'radial-gradient(320px circle at var(--mx, 50%) var(--my, 50%), rgba(0, 0, 0, 0.06), transparent 70%)',
          }}
        />
        <div className="relative flex flex-col gap-md">
          <div className="flex items-center justify-between gap-md">
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
              PEER-TO-PEER SOLAR MICROGRID
            </span>
            <span
              ref={coordsRef}
              className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums"
            >
              BUS 01–10 · 0.95–1.05 PU
            </span>
          </div>
          <div
            aria-label="NeighborGrid"
            className="font-display font-bold tracking-tight leading-none text-light-on-surface flex flex-wrap items-baseline justify-center text-center"
            style={{ fontSize: 'clamp(3.25rem, 11vw, 9.5rem)', letterSpacing: '-0.04em' }}
          >
            {WORD.map((char, idx) => (
              <span
                key={`${char}-${idx}`}
                ref={(el) => {
                  charRefs.current[idx] = el;
                }}
                className="inline-block will-change-transform"
              >
                {char}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Credits Bar */}
      <div className="border-t border-light-outline-variant bg-light-surface-container-low">
        <div className="max-w-[1360px] mx-auto px-lg py-md flex flex-wrap items-center justify-between gap-md text-body-sm">
          <div className="flex flex-wrap items-center gap-x-sm gap-y-xs text-light-on-surface-variant">
            <span>
              Built by{' '}
              <a
                href="https://github.com/dilipsai08"
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-light-on-surface underline underline-offset-2 hover:opacity-75"
              >
                Dilip Sai
              </a>
            </span>
            <span aria-hidden="true">·</span>
            <a
              href="https://github.com/dilipsai08/NeighborGrid"
              target="_blank"
              rel="noreferrer"
              className="font-mono text-mono-sm text-light-on-surface hover:underline underline-offset-2"
            >
              github.com/dilipsai08/NeighborGrid
            </a>
            <span aria-hidden="true">·</span>
            <span>Telangana Assumption Model (DERC / UPERC / KERC Pilots)</span>
          </div>
          <p className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
            React · FastAPI · LangGraph · Pandapower · PVLib
          </p>
        </div>
      </div>
    </footer>
  );
}
