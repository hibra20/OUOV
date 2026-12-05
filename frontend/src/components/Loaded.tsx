import { useEffect, useState, type ReactNode } from 'react';

/** Shows what ``load`` brings, or why it brings nothing. Loads again when ``version`` changes. */
export function Loaded<T>({ load, version, children }: { load: () => Promise<T>; version?: unknown; children: (value: T) => ReactNode }) {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let current = true;
    setError('');
    load().then((next) => { if (current) setValue(next); }).catch((problem) => { if (current) setError(problem.message); });
    return () => { current = false; };
  }, [version]); // `load` is written inline by the caller; `version` says when its result changed
  if (error) return <p className="missing window-note" role="alert">Anzeige nicht möglich: {error}</p>;
  if (value === null) return <p className="note window-note"><span className="validation-spinner" /> Wird gelesen …</p>;
  return <>{children(value)}</>;
}
