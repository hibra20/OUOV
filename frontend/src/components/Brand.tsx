const PATHS = {
  plus: 'M10 4v12M4 10h12',
  upload: 'M10 13V3m0 0L6 7m4-4 4 4M4 13v4h12v-4',
  download: 'M10 3v10m0 0 4-4m-4 4-4-4M4 13v4h12v-4',
  alert: 'M10 3 18 17H2L10 3Zm0 5v4m0 2.6v.1',
  close: 'm5 5 10 10M15 5 5 15',
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return <svg className="icon" viewBox="0 0 20 20" aria-hidden="true"><path d={PATHS[name]} /></svg>;
}

export const APP_NAME = 'MYOP-Outage-Visualisation';
export const APP_SUBTITLE = '(Outage Visualisation)';

/** The mark: a circuit between two busbars, laid over a highlight. */
export function Brand() {
  return (
    <div className="brand">
      <svg className="brand-mark" viewBox="0 0 44 44" fill="none" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M9 32V21l9-9h8l9 9v11" stroke="#c4b5a2" strokeWidth="10" />
        <path d="M9 32V21l9-9h8l9 9v11" stroke="#49443c" strokeWidth="2" />
        <path d="M3 35h13M28 35h13" stroke="#49443c" strokeWidth="3.4" />
      </svg>
      <div><strong>{APP_NAME}</strong><small>{APP_SUBTITLE}</small></div>
    </div>
  );
}

/** A small invented net for the start page, with one circuit highlighted. */
export function Sculpture() {
  return (
    <div className="sculpture" aria-hidden="true">
      <svg viewBox="0 0 300 260">
        <path d="M70 70V56l16-16h128l16 16v14" stroke="#f59e0b" strokeOpacity="0.45" strokeWidth="18" />
        <path d="M70 70V56l16-16h128l16 16v14" stroke="#d62027" strokeWidth="3" />
        <path d="M86 70v34l16 16h96l16-16V70" stroke="#d62027" strokeWidth="3" />
        <path d="M60 190v-30l16-16h40" stroke="#008a45" strokeWidth="3" />
        <path d="M240 190v-30l-16-16h-40" stroke="#008a45" strokeWidth="3" strokeDasharray="8 8" />
        <path d="M116 144h68" stroke="#008a45" strokeWidth="7" />
        <path d="M44 70h60M196 70h60" stroke="#d62027" strokeWidth="8" />
        <path d="M34 196h62M204 196h62" stroke="#008a45" strokeWidth="8" />
      </svg>
    </div>
  );
}
