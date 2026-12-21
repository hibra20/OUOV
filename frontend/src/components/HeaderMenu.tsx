/** A category of the header: one button that opens a list of actions. */
import { useEffect, useId, useRef, useState } from 'react';

export interface MenuAction {
  label: string;
  hint?: string; // second line, says what the action does
  on?: boolean; // for actions that switch something: is it on?
  run: () => void;
}

export function HeaderMenu({ label, tour, items }: {
  label: string;
  tour?: string; // value of data-tour for the introduction
  items: (MenuAction | false | null | undefined)[];
}) {
  const shown = items.filter((item): item is MenuAction => !!item);
  const root = useRef<HTMLDivElement>(null), opener = useRef<HTMLButtonElement>(null);
  const focusLast = useRef(false);
  const [open, setOpen] = useState(false);
  const id = useId();
  const entries = () => [...root.current!.querySelectorAll<HTMLButtonElement>('[role^="menuitem"]')];
  const show = (last = false) => { focusLast.current = last; setOpen(true); };

  useEffect(() => {
    if (!open) return;
    entries().at(focusLast.current ? -1 : 0)?.focus();
    const outside = (event: Event) => { if (!root.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener('pointerdown', outside, true);
    return () => document.removeEventListener('pointerdown', outside, true);
  }, [open]);

  if (!shown.length) return null;
  return (
    <div className="header-menu" ref={root} onBlur={(event) => {
      if (event.relatedTarget && !root.current?.contains(event.relatedTarget)) setOpen(false);
    }}>
      <button ref={opener} data-tour={tour} aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined}
        className={shown.some((item) => item.on) ? 'active' : undefined}
        onClick={() => (open ? setOpen(false) : show())}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
          event.preventDefault(); show(event.key === 'ArrowUp');
        }}>
        {label}<svg className="icon" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 8 5 5 5-5" /></svg>
      </button>
      {open && <div className="header-menu-list" id={id} role="menu" aria-label={label} onKeyDown={(event) => {
        if (event.key === 'Tab') { setOpen(false); return; }
        if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); setOpen(false); opener.current?.focus(); return; }
        const all = entries(), at = all.indexOf(document.activeElement as HTMLButtonElement);
        const next = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[event.key];
        if (next === undefined) return;
        event.preventDefault(); all[(next + all.length) % all.length]?.focus();
      }}>
        {shown.map((item) => (
          <button key={item.label} tabIndex={-1} role={item.on === undefined ? 'menuitem' : 'menuitemcheckbox'} aria-checked={item.on}
            onClick={() => { opener.current?.focus(); setOpen(false); item.run(); }}>
            <b>{item.label}</b>{item.hint && <small>{item.hint}</small>}
          </button>
        ))}
      </div>}
    </div>
  );
}
