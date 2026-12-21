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
  ['380', '380 kV', "Lines and substations with 380 kV only"],
  ['380/220', '380/220 kV', "Substations with both voltage levels and transformers"],
  ['220', '220 kV', "Lines and substations with 220 kV only"],
];

type Switch = 'overhead' | 'cable' | 'transformers' | 'junctions' | 'transitions' | 'stationNames' | 'lineNames';
const SWITCHES: [Switch, string][] = [
  ['overhead', "Overhead lines"],
  ['cable', "Cables"],
  ['transformers', "Transformers"],
  ['junctions', "Junctions"],
  ['transitions', "Cable transitions"],
  ['stationNames', "Substation names"],
  ['lineNames', "Line and point names"],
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
  // Quick filters use the existing switches, so saved views and exports keep working unchanged.
  const lines = visibility.overhead || visibility.cable || visibility.junctions || visibility.transitions;
  const substationsOnly = !lines;
  const quick = (on: boolean) => ({ overhead: on, cable: on, junctions: on, transitions: on, lineNames: on });
  const only = (level: Level) => onChange({ ...visibility, levels: { '380': false, '380/220': false, '220': false, [level]: true } });

  return (
    <Section id="show" title="Show on map" badge={changed ? "restricted" : undefined}>
      {changed && <button className="link reset" onClick={onReset}>Show all</button>}
      <div className="chips quick" role="group" aria-label="Quick filters">
        <button aria-pressed={substationsOnly} title="Hide all lines, cables, junctions and line names; keep the substations"
          onClick={() => onChange({ ...visibility, ...quick(substationsOnly) })}>Substations only</button>
        <button aria-pressed={!visibility.transformers} title="Hide all transformers"
          onClick={() => onChange({ ...visibility, transformers: !visibility.transformers })}>No transformers</button>
        <button aria-pressed={!visibility.levels['380']} title="Hide all 380 kV lines and substations"
          onClick={() => onChange({ ...visibility, levels: { ...visibility.levels, '380': !visibility.levels['380'] } })}>No 380 kV</button>
        <button aria-pressed={!visibility.levels['220']} title="Hide all 220 kV lines and substations"
          onClick={() => onChange({ ...visibility, levels: { ...visibility.levels, '220': !visibility.levels['220'] } })}>No 220 kV</button>
      </div>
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
          <button className="link" onClick={() => only(level)} aria-label={`show only ${label}`}>only</button>
        </div>
      ))}
      <details>
        <summary>Equipment and names</summary>
        {SWITCHES.map(([key, label]) => (
          <label key={key} className="check">
            <input type="checkbox" checked={visibility[key]} onChange={(e) => onChange({ ...visibility, [key]: e.target.checked })} />
            {label}
          </label>
        ))}
      </details>
      <details>
        <summary>Operator<span className="count">{visibility.hiddenOperators.length ? `${visibility.hiddenOperators.length} off` : "all"}</span></summary>
        <div className="chips">
          <button onClick={() => onChange({ ...visibility, hiddenOperators: [] })}>all</button>
          <button onClick={() => onChange({ ...visibility, hiddenOperators: counts.operators })}>none</button>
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
