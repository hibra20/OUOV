export function PaneToggle({ title, collapsed = false, direction, onClick, className = '' }: {
  title: string; collapsed?: boolean; direction: 'left' | 'right' | 'up' | 'down'; onClick: () => void; className?: string;
}) {
  const label = `${title} ${collapsed ? 'einblenden' : 'ausblenden'}`;
  return <button className={`pane-toggle ${className}`} onClick={onClick} aria-label={label} title={label} aria-expanded={!collapsed}>
    <svg viewBox="0 0 16 16" aria-hidden="true" style={{ transform: `rotate(${({ left: 0, up: 90, right: 180, down: 270 })[direction]}deg)` }}><path d="m10 4-4 4 4 4" /></svg>
  </button>;
}
