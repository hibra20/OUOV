import { useState } from 'react';

interface Props {
  id: string;
  title: string;
  badge?: React.ReactNode;
  closed?: boolean; // how it starts the first time
  children: React.ReactNode;
}

function remembered(key: string): boolean | null {
  try {
    const value = localStorage.getItem(key);
    return value === null ? null : value === '1';
  } catch {
    return null;
  }
}

/** A block of the filter rail that can be folded away; stays as the user left it. */
export function Section({ id, title, badge, closed, children }: Props) {
  const key = `outage-visualisation.section.${id}`;
  const [open, setOpen] = useState(() => remembered(key) ?? !closed);
  return (
    <details className="section" data-tour={id} open={open} onToggle={(e) => {
      const next = e.currentTarget.open;
      if (next === open) return;
      setOpen(next);
      try {
        localStorage.setItem(key, next ? '1' : '0');
      } catch {
        // not remembered then
      }
    }}>
      <summary><span>{title}</span>{badge !== undefined && <span className="count">{badge}</span>}</summary>
      <div className="section-body">{children}</div>
    </details>
  );
}
