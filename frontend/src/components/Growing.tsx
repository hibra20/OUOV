import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react';

/** Marks the end of what is drawn so far; asks for more shortly before it is scrolled to. */
function More({ as: Tag, onSeen }: { as: 'div' | 'li' | 'tr'; onSeen: () => void }) {
  const probe = useRef<HTMLElement>(null);
  useEffect(() => {
    const observer = new IntersectionObserver((entries) => entries.some((e) => e.isIntersecting) && onSeen());
    observer.observe(probe.current!);
    return () => observer.disconnect();
  }, [onSeen]);
  const mark = <span ref={probe as React.RefObject<HTMLSpanElement>} className="more" />;
  return Tag === 'tr' ? <tr><td colSpan={3}>{mark}</td></tr> : <Tag className="more-row">{mark}</Tag>;
}

/**
 * A long list that is drawn as far as it is looked at. Nothing is left out: scrolling on draws
 * the rest. A whole year of a large plan would otherwise be hundreds of thousands of elements.
 */
export function Growing<T>({ items, resetKey, render, as = 'li', step = 100 }: {
  items: T[];
  resetKey: unknown; // when this changes the list starts from its beginning again
  render: (item: T, position: number) => ReactNode;
  as?: 'div' | 'li' | 'tr';
  step?: number;
}) {
  const [state, setState] = useState({ key: resetKey, limit: step });
  const limit = state.key === resetKey ? state.limit : step;
  const everything = typeof IntersectionObserver === 'undefined';
  const shown = everything ? items : items.slice(0, limit);
  return (
    <>
      {shown.map((item, i) => <Fragment key={i}>{render(item, i)}</Fragment>)}
      {/* a new probe after every step: if it is still in sight it reports again */}
      {shown.length < items.length && <More key={limit} as={as} onSeen={() => setState({ key: resetKey, limit: limit + step })} />}
    </>
  );
}
