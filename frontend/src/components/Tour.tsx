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
    title: 'Willkommen bei GridHorizon',
    text: 'GridHorizon zeigt Freischaltungen, Außerbetriebnahmen, Inbetriebnahmen und Projekte über mehrere Jahre auf deiner Netzkarte. Alles bleibt auf diesem Rechner. Die kurze Einführung zeigt, was wo ist.',
  },
  {
    target: 'load', title: 'Netzkarte laden',
    text: 'Schritt 1: SVG laden, Prüfergebnis ansehen und die Karte übernehmen. Ihr Dateiname und „Geladen“ bestätigen den Upload. Danach wird Schritt 2 zum Laden des Excel-Plans freigeschaltet.',
  },
  {
    target: 'template', title: 'Excel-Vorlage holen',
    text: 'Die Vorlage enthält alle Betriebsmittel der geladenen Karte. Fülle das Blatt „Massnahmen“ aus: eine Zeile je Maßnahme und Betriebsmittel.',
  },
  {
    target: 'import', title: 'Plan importieren',
    text: 'Nichts wird stillschweigend übergangen: Was nicht dargestellt werden kann, wird mit Blatt, Zeile und Grund gemeldet.',
  },
  {
    target: 'search', title: 'Betriebsmittel suchen',
    text: 'Name oder Kennung eingeben und den Treffer anklicken: Die Karte springt dorthin.',
  },
  {
    target: 'show', title: 'Auf der Karte zeigen',
    text: '380 kV, 380/220 kV und 220 kV einzeln ein- und ausblenden, „nur“ zeigt genau eine Ebene. Darunter: Freileitungen, Kabel, Trafos, Namen und Betreiber.',
  },
  {
    target: 'view', title: 'Maßnahmen oder Netzstand',
    text: '„Maßnahmen“ hebt hervor. „Netzstand“ zeigt das Netz am letzten Tag des Zeitraums: Außer Betrieb Genommenes und noch nicht in Betrieb Gesetztes verschwindet.',
  },
  {
    target: 'kinds', title: 'Hervorheben und filtern',
    text: 'Freischaltungen, ABN, IBN und Projekte einzeln an- und abschalten. Darunter lässt sich nach Status, Projekt und ÜNB einschränken.',
  },
  {
    target: 'map', title: 'Die Netzkarte',
    text: 'Ziehen verschiebt, das Mausrad zoomt, ein Klick wählt ein Betriebsmittel aus. „Ganze Karte“ zeigt wieder alles.',
  },
  {
    target: 'gantt', title: 'Zeitplan',
    text: 'Den Zeitraum mit „von“ und „bis“ oder Tag bis Jahr wählen, mit ◀ ▶ blättern, im Streifen „Gesamtplan“ klicken oder ziehen. Der Knopf über den Namen filtert wie in Excel.',
  },
  {
    target: 'simulate', title: 'Zeitsimulation',
    text: 'Dieser Knopf durchläuft den Zeitraum des Zeitplans Schritt für Schritt; Karte und Details zeigen den jeweiligen Schritt. „Pause“ hält an, „Stopp“ zeigt wieder den ganzen Zeitraum. Schritt (Tag, Woche, Monat) und Tempo sind wählbar.',
  },
  {
    target: 'side', title: 'Details und Hinweise',
    text: 'Maßnahmen im Zeitraum, Hinweise wie Überschneidungen oder parallele Stromkreise und Meldungen zum Import. Nach Klick auf ein Betriebsmittel stehen oben seine Daten. Die Hinweise ersetzen keine Netzberechnung.',
  },
  {
    target: 'views', title: 'Platz schaffen',
    text: 'Die kleinen Pfeile an Filter, Zeitplan und Details blenden die Bereiche aus und ein. Die grauen Griffe zwischen den Bereichen lassen sich ziehen, ein Doppelklick stellt sie zurück.',
  },
  {
    target: 'export', title: 'Weitergeben',
    text: 'Die Karte mit den Hervorhebungen als SVG oder PNG speichern.',
  },
  {
    target: 'home', title: 'Zur Startseite zurück',
    text: 'Klicke oben links auf das GridHorizon-Logo. Nach deiner Bestätigung werden Netzkarte und Plan geschlossen und der bisherige Stand einschließlich MYOP-Dokumentation lokal archiviert. Auf der Startseite wählst du beide Dateien neu aus: zuerst die SVG-Netzkarte, dann den Excel-Plan. Mit „Abbrechen“ bleibst du im geladenen Stand.',
  },
  {
    target: 'help', title: 'Das war’s',
    text: 'Diese Einführung findest du jederzeit hier wieder. GridHorizon ist eine Planungsdarstellung: Eine geplante Freischaltung ist keine Schaltfreigabe.',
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
        <button className="skip" onClick={close}>Überspringen</button>
        <button className="primary" autoFocus onClick={() => { setIndex(1); onDemo(); }}>Mit Beispiel zeigen</button>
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
          {!last && <button className="skip" onClick={close}>Überspringen</button>}
          {at > 0 && <button onClick={() => go(at - 1)}>Zurück</button>}
          <button className="primary" autoFocus onClick={() => (last ? close() : go(at + 1))}>{last ? 'Fertig' : 'Weiter'}</button>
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
