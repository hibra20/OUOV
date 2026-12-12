import { useEffect, useRef } from 'react';
import type { Issue } from '../types';
import { Growing } from './Growing';

interface Props {
  filename: string;
  problems: Issue[]; // the errors of an imported plan
  onClose: () => void;
  onDetails: () => void;
}

const REASON = { missing: "not in the map", mismatch: "does not belong to the circuit", undrawn: "no symbol in the map" };

function Table({ rows }: { rows: Issue[] }) {
  return (
    <table className="issues">
      <thead><tr><th>Measure / Project</th><th>Equipment</th><th>Reason</th><th>Sheet, row</th></tr></thead>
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
            ? `⚠ ${equipment.length} ${equipment.length === 1 ? 'piece' : 'pieces'} of equipment cannot be highlighted`
            : `⚠ ${others.length} ${others.length === 1 ? "row was" : "rows were"} not imported`}
        </h2>
        <p>These entries from <b>{filename}</b> are missing from the map. Please review before coordination.</p>
        <div className="scroll">
          {equipment.length > 0 && <Table rows={equipment} />}
          {others.length > 0 && (
            <>
              {equipment.length > 0 && <p>Also {others.length} {others.length === 1 ? 'row' : 'rows'} with other errors:</p>}
              <ul><Growing items={others} resetKey={others.length} render={(i) => <li>{i.sheet}, row {i.row}: {i.column && `${i.column}: `}{i.message}{i.fix && <small className="issue-hint">{i.fix}</small>}</li>} /></ul>
            </>
          )}
        </div>
        <div className="actions">
          <button onClick={onDetails}>Show all messages</button>
          <button ref={confirm} className="primary" onClick={onClose}>Understood</button>
        </div>
      </div>
    </div>
  );
}
