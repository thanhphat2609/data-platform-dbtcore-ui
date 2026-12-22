import { useEffect, useRef } from "react";
import { AnsiLine } from "./AnsiLine";

/** A log that stays at its end while new lines come, until the reader scrolls up. */
export function LogView({ lines, label, className = "" }: { lines: string[]; label: string; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  useEffect(() => {
    if (atEnd.current && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines]);
  return (
    <div
      className={`log ${className}`}
      ref={box}
      role="log"
      aria-live="off"
      aria-label={label}
      tabIndex={0}
      onScroll={(e) => {
        const el = e.currentTarget;
        atEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
      }}
    >
      {lines.map((l, i) => (
        <AnsiLine key={i} text={l} />
      ))}
    </div>
  );
}
