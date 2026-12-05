const PATHS = {
  plus: 'M10 4v12M4 10h12',
  upload: 'M10 13V3m0 0L6 7m4-4 4 4M4 13v4h12v-4',
  download: 'M10 3v10m0 0 4-4m-4 4-4-4M4 13v4h12v-4',
  alert: 'M10 3 18 17H2L10 3Zm0 5v4m0 2.6v.1',
  close: 'm5 5 10 10M15 5 5 15',
  expand: 'M7 3H3v4m10-4h4v4M3 13v4h4m10-4v4h-4',
  shrink: 'M3 7h4V3m6 0v4h4M7 17v-4H3m14 0h-4v4',
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return <svg className="icon" viewBox="0 0 20 20" aria-hidden="true"><path d={PATHS[name]} /></svg>;
}

export const APP_NAME = 'GridHorizon';
export const APP_SUBTITLE = 'Multi-Year Outage Coordination';

/** The mark: a calendar with an open switch. Same drawing as release/icons/gridhorizon.svg. */
export function Brand({ onHome }: { onHome?: () => void }) {
  return (
    <button className="brand" onClick={onHome} aria-label="GridHorizon · Zur Startseite" title="Zur Startseite · nach Bestätigung Dateien neu wählen" data-tour="home">
      <svg className="brand-mark" viewBox="235 235 780 780" fill="none" stroke="#726554" strokeLinecap="round" aria-hidden="true">
        <rect x="259" y="341" width="732" height="653" rx="94" strokeWidth="42" />
        <path d="M270 512H980" strokeWidth="40" strokeLinecap="butt" />
        <path d="M444 263V385M807 263V385" strokeWidth="56" />
        <circle cx="392.5" cy="776" r="49.5" strokeWidth="31" />
        <circle cx="857.5" cy="776" r="49.5" strokeWidth="31" />
        <path d="M443 775.5H540M806 775.5H705" strokeWidth="31" strokeLinecap="butt" />
        <path d="M540 770L693 653" strokeWidth="31" />
        <circle cx="541.5" cy="774" r="30" fill="#726554" stroke="none" />
        <circle cx="704.5" cy="776" r="27" fill="#726554" stroke="none" />
      </svg>
      <div><strong>{APP_NAME}</strong><small>{APP_SUBTITLE}</small></div>
    </button>
  );
}
