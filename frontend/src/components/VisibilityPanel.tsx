import { useMemo } from 'react';
import { EVERYTHING, operatorsOf, stationParts, type Level, type Visibility } from '../map/visibility';
import type { Equipment } from '../types';
import { Section } from './Section';

interface Props {
  elements: Map<string, Equipment>;
  visibility: Visibility;
  manual: number; // equipment hidden one by one
  onChange: (visibility: Visibility) => void;
  onReset: () => void;
}

const LEVELS: [Level, string, string][] = [
  ['380', '380 kV', 'Leitungen und reine 380-kV-Anlagen'],
  ['380/220', '380/220 kV', 'Anlagen mit beiden Spannungen und Trafos'],
  ['220', '220 kV', 'Leitungen und reine 220-kV-Anlagen'],
];

type Switch = 'overhead' | 'cable' | 'transformers' | 'junctions' | 'transitions' | 'stationNames' | 'lineNames';
const SWITCHES: [Switch, string][] = [
  ['overhead', 'Freileitungen'],
  ['cable', 'Kabel'],
  ['transformers', 'Transformatoren'],
  ['junctions', 'Virtuelle Stationen'],
  ['transitions', 'Kabelübergänge'],
  ['stationNames', 'Anlagennamen'],
  ['lineNames', 'Leitungs- und Punktnamen'],
];

export function VisibilityPanel({ elements, visibility, manual, onChange, onReset }: Props) {
  const counts = useMemo(() => {
    const levels: Record<Level, number> = { '380': 0, '380/220': 0, '220': 0 };
    for (const station of stationParts(elements).values()) levels[station.level] += 1;
    const lines = { '380': 0, '220': 0 };
    const operators = new Set<string>();
    for (const e of elements.values()) {
      if (e.type === 'SK') lines[e.voltage === 220 ? '220' : '380'] += 1;
      if (e.type === 'SK' || e.type === 'UA') for (const o of operatorsOf(e)) operators.add(o);
    }
    return { levels, lines, operators: [...operators].sort((a, b) => a.localeCompare(b, 'de')) };
  }, [elements]);
  const changed = manual > 0 || JSON.stringify(visibility) !== JSON.stringify(EVERYTHING);
  const only = (level: Level) => onChange({ ...visibility, levels: { '380': false, '380/220': false, '220': false, [level]: true } });

  return (
    <Section id="show" title="Auf der Karte zeigen" badge={changed ? 'eingeschränkt' : undefined}>
      {changed && <button className="link reset" onClick={onReset}>Alles einblenden</button>}
      {LEVELS.map(([level, label, hint]) => (
        <div key={level} className="level" title={hint}>
          <label className="check">
            <input type="checkbox" checked={visibility.levels[level]}
              onChange={(e) => onChange({ ...visibility, levels: { ...visibility.levels, [level]: e.target.checked } })} />
            <i className={`swatch v${level.replace('/', '-')}`} />
            {label}
            <span className="count">
              {counts.levels[level]} UA{level !== '380/220' && ` · ${counts.lines[level]} SK`}
            </span>
          </label>
          <button className="link" onClick={() => only(level)} aria-label={`nur ${label} zeigen`}>nur</button>
        </div>
      ))}
      <details>
        <summary>Betriebsmittel und Namen</summary>
        {SWITCHES.map(([key, label]) => (
          <label key={key} className="check">
            <input type="checkbox" checked={visibility[key]} onChange={(e) => onChange({ ...visibility, [key]: e.target.checked })} />
            {label}
          </label>
        ))}
      </details>
      <details>
        <summary>Betreiber<span className="count">{visibility.hiddenOperators.length ? `${visibility.hiddenOperators.length} aus` : 'alle'}</span></summary>
        <div className="chips">
          <button onClick={() => onChange({ ...visibility, hiddenOperators: [] })}>alle</button>
          <button onClick={() => onChange({ ...visibility, hiddenOperators: counts.operators })}>keine</button>
        </div>
        {counts.operators.map((operator) => (
          <label key={operator} className="check">
            <input type="checkbox" checked={!visibility.hiddenOperators.includes(operator)}
              onChange={(e) => onChange({ ...visibility, hiddenOperators: e.target.checked ? visibility.hiddenOperators.filter((o) => o !== operator) : [...visibility.hiddenOperators, operator] })} />
            {operator}
          </label>
        ))}
      </details>
    </Section>
  );
}
