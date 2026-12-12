/**
 * The introduction: points at one part of the interface after the other and says what it is
 * for. It starts by itself the first time, can be skipped at any step and called up again.
 * Parts are found by their `data-tour` attribute; what is not on the screen is left out.
 */
import { useEffect, useLayoutEffect, useRef, useState } from 'react';

export interface Step {
  target?: string; // value of data-tour; without one the card stands in the middle
  title: string;
  text: string;
}

export const STEPS: Step[] = [
  {
    title: "Welcome to GridHorizon",
    text: "GridHorizon displays outages, decommissioning, commissioning and projects across multiple years on your network map. Everything stays on this computer. This short introduction shows you around.",
  },
  {
    target: 'load', title: "Load network map",
    text: "Step 1: load an SVG, review validation results and import the map. Its filename and “Loaded” confirm the upload. Step 2 then becomes available for loading the Excel plan.",
  },
  {
    target: 'template', title: "Get Excel template",
    text: "The template contains all equipment in the loaded map. Complete the Measures sheet: one row per measure and equipment item.",
  },
  {
    target: 'import', title: "Import plan",
    text: "Nothing is silently skipped: anything that cannot be displayed is reported with its sheet, row and reason.",
  },
  {
    target: 'search', title: "Search equipment",
    text: "Enter a name or code and click a result to zoom to it on the map.",
  },
  {
    target: 'show', title: "Show on map",
    text: "Show or hide 380 kV, 380/220 kV and 220 kV separately. “Only” shows one level. Below are overhead lines, cables, transformers, names and operators.",
  },
  {
    target: 'view', title: "Measures or network state",
    text: "“Measures” highlights equipment. “Network state” shows the network on the last day of the range: decommissioned equipment and equipment not yet commissioned are hidden.",
  },
  {
    target: 'kinds', title: "Highlight and filter",
    text: "Switch outages, ABN, IBN and projects on or off separately. Below, filter by status, project and TSO.",
  },
  {
    target: 'map', title: "The network map",
    text: "Drag to pan, scroll to zoom and click to select equipment. “Fit whole map” restores the full view.",
  },
  {
    target: 'gantt', title: "Timeline",
    text: "Choose a range using “from” and “until” or the day-to-year buttons. Browse with ◀ ▶ or click and drag in “Full plan”. The button above the names filters like an Excel column.",
  },
  {
    target: 'simulate', title: "Date simulation",
    text: "This button steps through the timeline range; the map and details show each step. “Pause” holds the current step; “Stop” restores the full range. Choose a day, week or month step and the playback speed.",
  },
  {
    target: 'side', title: "Details and notices",
    text: "View measures in the date range, notices such as overlaps or parallel circuits, and import messages. Click equipment to see its data above. Notices do not replace a network calculation.",
  },
  {
    target: 'views', title: "Make space",
    text: "Use the small arrows on the filters, timeline and details to hide or show panels. Drag the grey dividers to resize panels; double-click to reset them.",
  },
  {
    target: 'export', title: "Share",
    text: "Save the map with its highlights as SVG or PNG.",
  },
  {
    target: 'home', title: "Return home",
    text: "Click the GridHorizon logo at the top left. After confirmation, the map and plan close and current work, including MYOP records, is archived locally. On the home page, select both files again: SVG map first, then Excel plan. “Cancel” keeps your current work open.",
  },
  {
    target: 'help', title: "You are ready",
    text: "You can reopen this introduction here at any time. GridHorizon is a planning visualisation: a planned outage is not a switching authorisation.",
  },
];

const SEEN = 'gridhorizon.tour.v1';

export function tourSeen(): boolean {
  try {
    return localStorage.getItem(SEEN) !== null;
  } catch {
    return true; // a browser that cannot remember would show it at every start
  }
}

function remember() {
  try {
    localStorage.setItem(SEEN, '1');
  } catch {
    // shown again next time then
  }
}

interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

type Size = Pick<Box, 'width' | 'height'>;

const GAP = 14; // between the part and its explanation
const EDGE = 10; // to the edge of the window

/** Where the card goes: below, above, right or left of the target, wherever it fits first. */
export function place(target: Box | null, card: Size, view: Size): { left: number; top: number } {
  const maxLeft = view.width - card.width - EDGE;
  const maxTop = view.height - card.height - EDGE;
  const inside = (left: number, top: number) => ({
    left: Math.round(Math.max(EDGE, Math.min(left, maxLeft))),
    top: Math.round(Math.max(EDGE, Math.min(top, maxTop))),
  });
  if (!target) return inside((view.width - card.width) / 2, (view.height - card.height) / 2);
  const centred = target.left + target.width / 2 - card.width / 2;
  const below = target.top + target.height + GAP;
  if (below <= maxTop) return inside(centred, below);
  const above = target.top - GAP - card.height;
  if (above >= EDGE) return inside(centred, above);
  const right = target.left + target.width + GAP;
  if (right <= maxLeft) return inside(right, target.top);
  const left = target.left - GAP - card.width;
  if (left >= EDGE) return inside(left, target.top);
  return inside(maxLeft, maxTop); // the part fills the window: stand in its corner
}

const find = (target: string) => {
  const element = document.querySelector(`[data-tour="${target}"]`);
  return element && !element.closest('[hidden]') ? element : null;
};

interface Props {
  hasMap: boolean;
  busy: boolean;
  onDemo: () => void; // load the example, so that there is something to point at
  onClose: () => void;
}

export function Tour({ hasMap, busy, onDemo, onClose }: Props) {
  const ready = hasMap && !busy;
  const [steps, setSteps] = useState<Step[]>([]);
  const [index, setIndex] = useState(0);
  useLayoutEffect(() => setSteps(ready ? STEPS.filter((s) => !s.target || find(s.target)) : []), [ready]);

  const close = () => {
    remember();
    onClose();
  };

  if (busy) return null;
  if (!hasMap) {
    return (
      <Card box={null} step={STEPS[0]} onKey={(name) => name === 'Escape' && close()}>
        <button className="skip" onClick={close}>Skip</button>
        <button className="primary" autoFocus onClick={() => { setIndex(1); onDemo(); }}>Show with example</button>
      </Card>
    );
  }
  if (!steps.length) return null;

  const at = Math.min(index, steps.length - 1);
  const last = at === steps.length - 1;
  const go = (to: number) => setIndex(Math.max(0, Math.min(to, steps.length - 1)));
  return (
    <Target key={at} name={steps[at].target}>
      {(box) => (
        <Card box={box} step={steps[at]} progress={`${at + 1} / ${steps.length}`}
          onKey={(name) => {
            if (name === 'Escape') close();
            if (name === 'ArrowRight') go(at + 1);
            if (name === 'ArrowLeft') go(at - 1);
          }}>
          {!last && <button className="skip" onClick={close}>Skip</button>}
          {at > 0 && <button onClick={() => go(at - 1)}>Back</button>}
          <button className="primary" autoFocus onClick={() => (last ? close() : go(at + 1))}>{last ? "Done" : "Continue"}</button>
        </Card>
      )}
    </Target>
  );
}

/** Follows the place of a part while the window or its content moves. */
function Target({ name, children }: { name?: string; children: (box: Box | null) => React.ReactNode }) {
  const [box, setBox] = useState<Box | null>(null);
  useLayoutEffect(() => {
    const element = name ? find(name) : null;
    if (!element) return;
    element.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
    const measure = () => {
      const { left, top, width, height } = element.getBoundingClientRect();
      setBox({ left, top, width, height });
    };
    measure();
    const settled = window.setTimeout(measure, 450); // areas that were just opened still move
    window.addEventListener('resize', measure);
    window.addEventListener('scroll', measure, true);
    return () => {
      window.clearTimeout(settled);
      window.removeEventListener('resize', measure);
      window.removeEventListener('scroll', measure, true);
    };
  }, [name]);
  return <>{children(box)}</>;
}

function Card({ box, step, progress, onKey, children }: {
  box: Box | null; step: Step; progress?: string; onKey: (key: string) => void; children: React.ReactNode;
}) {
  const card = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<Size>({ width: 360, height: 220 });
  useLayoutEffect(() => {
    const { offsetWidth: width, offsetHeight: height } = card.current!;
    if (width && (width !== size.width || height !== size.height)) setSize({ width, height });
  });
  // the keyboard belongs to the introduction while it is open
  useEffect(() => card.current?.querySelector<HTMLButtonElement>('button.primary')?.focus(), [step]);
  const spot = box && { left: box.left - 4, top: box.top - 4, width: box.width + 8, height: box.height + 8 };
  return (
    <div className={`tour${spot ? '' : ' dim'}`}>
      {spot && <div className="tour-spot" style={spot} />}
      <div ref={card} className="tour-card" role="dialog" aria-modal="true" aria-labelledby="tour-title"
        style={place(box, size, { width: window.innerWidth, height: window.innerHeight })}
        onKeyDown={(e) => {
          if (e.key === 'Tab') {
            const buttons = Array.from(card.current!.querySelectorAll('button'));
            const next = buttons.indexOf(document.activeElement as HTMLButtonElement) + (e.shiftKey ? -1 : 1);
            e.preventDefault();
            buttons[(next + buttons.length) % buttons.length]?.focus();
          } else onKey(e.key);
        }}>
        {progress && <small>{progress}</small>}
        <h2 id="tour-title">{step.title}</h2>
        <p>{step.text}</p>
        <div className="tour-foot">{children}</div>
      </div>
    </div>
  );
}
