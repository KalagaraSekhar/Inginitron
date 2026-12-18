import { useEffect, useRef, type RefObject } from "react";
import { drawScene, layoutScene, STILL_SECONDS, type Layout } from "./scene-geometry";

/** Extra pixels cost more than they show on a scene of thin lines. */
const MAX_PIXEL_RATIO = 1.75;

/** Draws the scene behind the page, centred on `anchor`. Purely decorative. */
export function Scene({ anchor, playing }: { anchor: RefObject<HTMLElement | null>; playing: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const clock = useRef(0);

  useEffect(() => {
    const element = canvas.current;
    const ctx = element?.getContext("2d");
    if (!element || !ctx) return;
    let layout: Layout | null = null;
    let pointer: { x: number; y: number } | null = null;
    let frame = 0;
    let previous = 0;

    const paint = () => { if (layout) drawScene(ctx, layout, playing ? clock.current : clock.current || STILL_SECONDS, pointer); };
    const tick = (now: number) => {
      // A hidden or stalled window resumes where it stopped instead of jumping ahead.
      clock.current += Math.min(0.1, previous ? (now - previous) / 1000 : 0);
      previous = now;
      paint();
      frame = requestAnimationFrame(tick);
    };
    const measure = () => {
      const { clientWidth: width, clientHeight: height } = element;
      const box = anchor.current?.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO);
      element.width = Math.round(width * ratio);
      element.height = Math.round(height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      layout = box && box.width > 0
        ? layoutScene(width, height, { x: box.left + box.width / 2, y: box.top + box.height / 2 }, { w: box.width, h: box.height })
        : null;
      if (layout) paint(); else ctx.clearRect(0, 0, width, height);
    };
    const onPointer = (event: PointerEvent) => { pointer = { x: event.clientX, y: event.clientY }; };
    const onLeave = () => { pointer = null; };

    const observer = new ResizeObserver(measure);
    observer.observe(element);
    if (anchor.current) observer.observe(anchor.current);
    void document.fonts?.ready.then(paint);
    if (playing) {
      window.addEventListener("pointermove", onPointer, { passive: true });
      document.documentElement.addEventListener("pointerleave", onLeave);
      frame = requestAnimationFrame(tick);
    }
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("pointermove", onPointer);
      document.documentElement.removeEventListener("pointerleave", onLeave);
    };
  }, [anchor, playing]);

  return <canvas ref={canvas} className="auth-scene" aria-hidden="true" />;
}
