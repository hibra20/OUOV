import { useEffect, useRef, useState, type PointerEvent, type ReactNode } from 'react';

/**
 * A window inside the program: it can be moved, resized and enlarged, and the program stays
 * usable beside it. ``modal`` is needed when it opens over a dialog.
 */
export function SubWindow({ title, children, onClose, modal = false }: {
  title: string; children: ReactNode; onClose: () => void; modal?: boolean;
}) {
  const frame = useRef<HTMLElement>(null);
  const [maximized, setMaximized] = useState(false);
  const [place, setPlace] = useState<{ left: number; top: number } | null>(null);

  useEffect(() => {
    if (!modal) return;
    const dialog = frame.current as HTMLDialogElement;
    dialog.showModal();
    return () => dialog.close();
  }, [modal]);

  const drag = (event: PointerEvent) => {
    if (maximized || (event.target as Element).closest('button')) return;
    const box = frame.current!.getBoundingClientRect();
    const from = { x: event.clientX - box.left, y: event.clientY - box.top };
    const move = (e: globalThis.PointerEvent) => setPlace({
      left: Math.min(Math.max(e.clientX - from.x, 80 - box.width), window.innerWidth - 80),
      top: Math.min(Math.max(e.clientY - from.y, 0), window.innerHeight - 40),
    });
    const stop = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', stop); };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', stop);
  };

  const content = <>
    <div className="subwindow-head" onPointerDown={drag} onDoubleClick={(e) => { if (!(e.target as Element).closest('button')) setMaximized((m) => !m); }}>
      <h2>{title}</h2>
      <button type="button" onClick={() => setMaximized((m) => !m)} aria-label={maximized ? 'Fenster verkleinern' : 'Fenster vergrößern'}>{maximized ? '❐' : '□'}</button>
      <button type="button" onClick={onClose} aria-label="Fenster schließen">×</button>
    </div>
    <div className="subwindow-body">{children}</div>
  </>;
  const shared = { className: `subwindow${maximized ? ' maximized' : ''}`, 'aria-label': title, style: maximized || !place ? undefined : place };
  return modal
    ? <dialog {...shared} ref={frame as React.RefObject<HTMLDialogElement>} onCancel={(e) => { e.preventDefault(); e.stopPropagation(); onClose(); }}>{content}</dialog>
    : <section {...shared} ref={frame} role="dialog" onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}>{content}</section>;
}
