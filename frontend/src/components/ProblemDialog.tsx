import { useEffect, useRef } from 'react';
import type { Issue } from '../types';
import { Growing } from './Growing';

interface Props {
  filename: string;
  problems: Issue[]; // the errors of an imported plan
  onClose: () => void;
  onDetails: () => void;
}

const REASON = { missing: 'nicht in der Karte', mismatch: 'passt nicht zum Stromkreis', undrawn: 'ohne Symbol in der Karte' };

function Table({ rows }: { rows: Issue[] }) {
  return (
    <table className="issues">
      <thead><tr><th>Maßnahme / Projekt</th><th>Betriebsmittel</th><th>Grund</th><th>Blatt, Zeile</th></tr></thead>
      <tbody>
        <Growing as="tr" items={rows} resetKey={rows.length} render={(i) => (
          <tr className="error">
            <td><code>{i.entry ?? '–'}</code></td><td><code>{i.reference}</code></td><td>{REASON[i.kind!]}{i.fix && <small className="issue-hint">{i.fix}</small>}</td><td>{i.sheet}, {i.row}</td>
          </tr>
        )} />
      </tbody>
    </table>
  );
}

export function ProblemDialog({ filename, problems, onClose, onDetails }: Props) {
  const confirm = useRef<HTMLButtonElement>(null);
  useEffect(() => confirm.current?.focus(), []);
  const equipment = problems.filter((i) => i.kind);
  const others = problems.filter((i) => !i.kind);
  return (
    <div className="overlay" onKeyDown={(e) => e.key === 'Escape' && onClose()}>
      <div className="dialog" role="alertdialog" aria-modal="true" aria-labelledby="problem-title">
        <h2 id="problem-title">
          {equipment.length
            ? `⚠ ${equipment.length} Betriebsmittel ${equipment.length === 1 ? 'kann' : 'können'} nicht hervorgehoben werden`
            : `⚠ ${others.length} ${others.length === 1 ? 'Zeile wurde' : 'Zeilen wurden'} nicht übernommen`}
        </h2>
        <p>Diese Einträge aus <b>{filename}</b> fehlen auf der Karte. Bitte vor der Abstimmung prüfen.</p>
        <div className="scroll">
          {equipment.length > 0 && <Table rows={equipment} />}
          {others.length > 0 && (
            <>
              {equipment.length > 0 && <p>Außerdem {others.length} Zeilen mit anderen Fehlern:</p>}
              <ul><Growing items={others} resetKey={others.length} render={(i) => <li>{i.sheet}, Zeile {i.row}: {i.column && `${i.column}: `}{i.message}{i.fix && <small className="issue-hint">{i.fix}</small>}</li>} /></ul>
            </>
          )}
        </div>
        <div className="actions">
          <button onClick={onDetails}>Alle Meldungen anzeigen</button>
          <button ref={confirm} className="primary" onClick={onClose}>Verstanden</button>
        </div>
      </div>
    </div>
  );
}
