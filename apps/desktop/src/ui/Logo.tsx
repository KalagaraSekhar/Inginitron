/** Outlined from Red Hat Display, so the wordmark looks the same before fonts load. */
const WORDMARK = "M2.17 24V0H7.15V24ZM14.1 24V0H18.83L30.73 15.48V0H35.42V24H31.02L18.79 7.98V24ZM54.17 24.38Q51.5 24.38 49.19 23.43Q46.88 22.48 45.13 20.78Q43.39 19.09 42.42 16.84Q41.44 14.6 41.44 12Q41.44 9.4 42.41 7.16Q43.38 4.91 45.1 3.22Q46.82 1.52 49.13 0.57Q51.44 -0.38 54.09 -0.38Q57.07 -0.38 59.71 0.81Q62.35 2 64.07 4.11L60.59 7.3Q59.37 5.78 57.7 4.99Q56.02 4.2 54.09 4.2Q52.48 4.2 51.11 4.79Q49.73 5.39 48.71 6.43Q47.69 7.48 47.12 8.9Q46.56 10.32 46.56 12Q46.56 13.67 47.13 15.11Q47.71 16.54 48.76 17.6Q49.81 18.66 51.2 19.26Q52.6 19.85 54.24 19.85Q55.93 19.85 57.31 19.21Q58.7 18.56 59.63 17.42Q60.56 16.29 60.87 14.84H53.79V10.52H66.2V12.05Q66.2 14.7 65.3 16.94Q64.39 19.19 62.78 20.86Q61.17 22.54 58.97 23.46Q56.77 24.38 54.17 24.38ZM72.2 24V0H77.18V24ZM84.13 24V0H88.86L100.76 15.48V0H105.45V24H101.05L88.82 7.98V24ZM112.41 24V0H117.39V24ZM130.85 24V4.41H122.77V0H143.91V4.41H135.83V24ZM149.29 24V0H161Q163.44 0 165.31 0.94Q167.18 1.89 168.23 3.56Q169.29 5.24 169.29 7.43Q169.29 9.73 168.01 11.48Q166.73 13.24 164.62 14.1L169.9 24H164.36L159.66 14.81H154.27V24ZM154.27 10.74H160.56Q162.23 10.74 163.24 9.85Q164.26 8.96 164.26 7.51Q164.26 6.07 163.24 5.18Q162.23 4.29 160.56 4.29H154.27ZM186.93 24.38Q184.25 24.38 181.94 23.43Q179.64 22.49 177.9 20.79Q176.16 19.1 175.2 16.85Q174.23 14.61 174.23 12Q174.23 9.39 175.2 7.15Q176.17 4.9 177.91 3.21Q179.65 1.51 181.95 0.57Q184.25 -0.38 186.93 -0.38Q189.6 -0.38 191.9 0.57Q194.2 1.51 195.94 3.21Q197.68 4.9 198.65 7.15Q199.62 9.39 199.62 12Q199.62 14.61 198.65 16.85Q197.68 19.1 195.94 20.79Q194.2 22.49 191.9 23.43Q189.6 24.38 186.93 24.38ZM186.93 19.8Q188.54 19.8 189.92 19.21Q191.3 18.61 192.33 17.57Q193.35 16.52 193.93 15.08Q194.5 13.65 194.5 12Q194.5 10.32 193.93 8.9Q193.35 7.48 192.33 6.43Q191.3 5.39 189.93 4.79Q188.55 4.2 186.93 4.2Q185.32 4.2 183.93 4.79Q182.55 5.39 181.52 6.43Q180.5 7.48 179.92 8.9Q179.34 10.32 179.34 12Q179.34 13.65 179.92 15.08Q180.5 16.52 181.52 17.57Q182.55 18.61 183.93 19.21Q185.32 19.8 186.93 19.8ZM205.64 24V0H210.37L222.27 15.48V0H226.97V24H222.57L210.34 7.98V24Z";

type MarkProps = {
  size?: number;
  /** "enter" assembles the mark once, "busy" loops while something is running. */
  motion?: "none" | "enter" | "busy";
  mono?: boolean;
};

function MarkPaths({ mono }: { mono: boolean }) {
  return (
    <>
      <g fill="none" strokeWidth="6.5">
        <path className="mark-left" d="M26 9.5H19L6 32L19 54.5H26" stroke={mono ? "currentColor" : "var(--brand-blue)"} />
        <path className="mark-right" d="M38 9.5H45L58 32L45 54.5H38" stroke={mono ? "currentColor" : "var(--brand-violet)"} />
      </g>
      <path className="mark-axis" d="M32 12V52" stroke="currentColor" strokeWidth="3.4" />
      <circle className="mark-node" cx="32" cy="9.5" r="4" fill="currentColor" />
      <circle className="mark-node mark-node-end" cx="32" cy="54.5" r="4" fill="currentColor" />
      <path className="mark-core" d="M32 20.5L43.5 32L32 43.5L20.5 32Z" fill="currentColor" />
    </>
  );
}

/** Brackets closing around a core: the INGINITRON symbol. Decorative; label it where it stands alone. */
export function Mark({ size = 28, motion = "none", mono = false }: MarkProps) {
  return <svg className={`mark mark-${motion}`} width={size} height={size} viewBox="0 0 64 64" aria-hidden="true"><MarkPaths mono={mono} /></svg>;
}

export function Logo({ height = 28, motion = "none" }: { height?: number; motion?: MarkProps["motion"] }) {
  return (
    <svg className={`mark mark-${motion}`} width={height * 4.875} height={height} viewBox="0 0 312 64" role="img" aria-label="INGINITRON">
      <MarkPaths mono={false} />
      <path className="mark-word" transform="translate(78 20)" d={WORDMARK} fill="currentColor" />
    </svg>
  );
}
