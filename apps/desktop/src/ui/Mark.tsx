/** INGINITRON mark: three arcs (understand, engineer, validate) around a core. */
export function Mark({ size = 28, active = false }: { size?: number; active?: boolean }) {
  return (
    <svg className={`mark${active ? " mark-active" : ""}`} width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <g className="mark-ring" strokeWidth="5" strokeLinecap="butt">
        <path d="M26.4 5.2 A19 19 0 0 1 41.5 31.4" stroke="var(--understand)" />
        <path d="M39.1 35.6 A19 19 0 0 1 8.9 35.6" stroke="var(--engineer)" />
        <path d="M6.5 31.4 A19 19 0 0 1 21.6 5.2" stroke="var(--validate)" />
      </g>
      <path d="M18 14h12v4.5h-3.4v11H30V34H18v-4.5h3.4v-11H18z" fill="currentColor" />
    </svg>
  );
}

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className="brand">
      <Mark size={28} />
      {!compact && <span className="brand-name">INGINITRON</span>}
    </span>
  );
}
