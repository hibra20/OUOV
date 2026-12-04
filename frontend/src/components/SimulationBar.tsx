import { SPEEDS, STEPS, label } from '../simulation';
import type { SimulationControl } from '../useSimulation';

/** The player of the time simulation: a single button until it runs, then pause, stop and settings. */
export function SimulationBar({ simulation: { state, step, pace, play, pause, stop, setStep, setPace } }: { simulation: SimulationControl }) {
  return (
    <div className="player timeline-player" role="group" aria-label="Zeitsimulation" data-tour="simulate">
      <button className="play" onClick={play} disabled={state?.playing}
        title={state ? 'Simulation fortsetzen' : 'Den Zeitraum des Zeitplans Schritt für Schritt durchlaufen'}>
        ▶ {state ? 'Weiter' : 'Zeitsimulation'}
      </button>
      {state && (
        <>
          <button onClick={pause} disabled={!state.playing} title="Beim aktuellen Schritt anhalten">❚❚ Pause</button>
          <button onClick={stop} title="Simulation beenden und wieder den ganzen Zeitraum zeigen">■ Stopp</button>
          <select aria-label="Schritt" title="Länge eines Schritts" value={step} onChange={(e) => setStep(Number(e.target.value))}>
            {STEPS.map(([name, days]) => <option key={days} value={days}>je {name}</option>)}
          </select>
          <select aria-label="Tempo" title="Tempo" value={pace} onChange={(e) => setPace(Number(e.target.value))}>
            {SPEEDS.map(([name, ms]) => <option key={ms} value={ms}>{name}</option>)}
          </select>
          <output>{label(state)}</output>
        </>
      )}
    </div>
  );
}
