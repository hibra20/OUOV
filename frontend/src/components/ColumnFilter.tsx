/** The filter of the name column, built like the one of an Excel column. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { matchName } from '../timescale';
import { Growing } from './Growing';

export interface Option {
  id: string; // measure
  names: string; // its equipment
  text: string; // what the search looks through, in lower case
}

interface Props {
  options: Option[];
  listed: Set<string>; // measures the present window and filters would list; the others are pale
  chosen: Set<string> | null; // null: no filter
  onApply: (chosen: Set<string> | null) => void;
}

export function ColumnFilter({ options, listed, chosen, onApply }: Props) {
  const opener = useRef<HTMLButtonElement>(null);
  const [anchor, setAnchor] = useState<DOMRect | null>(null);
  const close = () => {
    setAnchor(null);
    opener.current?.focus();
  };
  return (
    <>
      <button ref={opener} className={`column-filter${chosen ? ' on' : ''}`} aria-haspopup="dialog" aria-expanded={anchor !== null}
        title="Maßnahmen für den Zeitplan auswählen"
        onClick={() => setAnchor(anchor ? null : opener.current!.getBoundingClientRect())}>
        <span>{chosen ? `${chosen.size} ausgewählt` : 'Alle Maßnahmen'}</span>
        <svg viewBox="0 0 20 20" aria-hidden="true">{chosen ? <path d="M3 4h14l-5 6v6l-4-2v-4L3 4Z" /> : <path d="m5 8 5 5 5-5" />}</svg>
      </button>
      {anchor && createPortal(
        <Menu options={options} listed={listed} chosen={chosen} anchor={anchor} opener={opener} onClose={close}
          onApply={(next) => { onApply(next); close(); }} />,
        document.body,
      )}
    </>
  );
}

function Menu({ options, listed, chosen, anchor, opener, onApply, onClose }: Props & {
  anchor: DOMRect; opener: React.RefObject<HTMLButtonElement | null>; onClose: () => void;
}) {
  const menu = useRef<HTMLFormElement>(null);
  const [query, setQuery] = useState('');
  const [off, setOff] = useState(() => new Set(chosen ? options.filter((o) => !chosen.has(o.id)).map((o) => o.id) : []));
  const [offFound, setOffFound] = useState(() => new Set<string>()); // a search starts with all its results ticked
  const searching = query.trim() !== '';
  const found = useMemo(() => (searching ? options.filter((o) => matchName(o.text, query)) : options), [options, query, searching]);
  const unticked = searching ? offFound : off;
  const setUnticked = searching ? setOffFound : setOff;
  const ticked = found.filter((o) => !unticked.has(o.id));

  const toggle = (id: string) => {
    const next = new Set(unticked);
    if (!next.delete(id)) next.add(id);
    setUnticked(next);
  };
  const toggleAll = () => setUnticked(new Set(ticked.length === found.length ? found.map((o) => o.id) : []));

  useEffect(() => {
    const outside = (event: Event) => {
      const target = event.target as Node;
      if (!menu.current?.contains(target) && !opener.current?.contains(target)) onClose();
    };
    document.addEventListener('pointerdown', outside);
    window.addEventListener('resize', onClose);
    return () => {
      document.removeEventListener('pointerdown', outside);
      window.removeEventListener('resize', onClose);
    };
  });

  // the chart lies at the bottom of the window: open to whichever side has more room
  const below = window.innerHeight - anchor.bottom;
  const up = below < 380 && anchor.top > below;
  const style: React.CSSProperties = {
    left: Math.max(8, Math.min(anchor.left, window.innerWidth - 368)),
    maxHeight: Math.max(220, Math.min(480, (up ? anchor.top : below) - 12)),
    ...(up ? { bottom: window.innerHeight - anchor.top + 6 } : { top: anchor.bottom + 6 }),
  };

  return (
    <form ref={menu} className="column-menu" role="dialog" aria-label="Maßnahmen filtern" style={style}
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
      onSubmit={(e) => {
        e.preventDefault();
        if (ticked.length) onApply(ticked.length === options.length ? null : new Set(ticked.map((o) => o.id)));
      }}>
      <input type="search" value={query} autoFocus placeholder="Suchen (mehrere mit Komma)" aria-label="In den Maßnahmen suchen"
        onChange={(e) => { setQuery(e.target.value); setOffFound(new Set()); }} />
      <label className="all">
        <input type="checkbox" checked={found.length > 0 && ticked.length === found.length} disabled={!found.length}
          ref={(box) => { if (box) box.indeterminate = ticked.length > 0 && ticked.length < found.length; }} onChange={toggleAll} />
        {searching ? '(Alle Suchergebnisse auswählen)' : '(Alle auswählen)'}
      </label>
      <ul>
        <Growing items={found} resetKey={query} render={(o) => (
          <li className={listed.has(o.id) ? undefined : 'outside'}>
            <label title={`${o.id}\n${o.names}${listed.has(o.id) ? '' : '\nnicht im gewählten Zeitraum oder durch andere Filter ausgeblendet'}`}>
              <input type="checkbox" checked={!unticked.has(o.id)} onChange={() => toggle(o.id)} />
              <code>{o.id}</code><span>{o.names}</span>
            </label>
          </li>
        )} />
        {!found.length && <li className="none">Keine Treffer</li>}
      </ul>
      <p>{ticked.length} von {found.length} angehakt · blass: nicht im Zeitraum</p>
      <div className="column-actions">
        <button type="button" disabled={!chosen} onClick={() => onApply(null)}>Filter löschen</button>
        <button type="button" onClick={onClose}>Abbrechen</button>
        <button type="submit" className="primary" disabled={!ticked.length}>OK</button>
      </div>
    </form>
  );
}
