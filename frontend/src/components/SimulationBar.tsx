import { SPEEDS, STEPS, label } from '../simulation';
import type { SimulationControl } from '../useSimulation';

/** The player of the time simulation: a single button until it runs, then pause, stop and settings. */
export function SimulationBar({ simulation: { state, step, pace, play, pause, stop, setStep, setPace } }: { simulation: SimulationControl }) {
  return (
    <div className="player timeline-player" role="group" aria-label="Date simulation" data-tour="simulate">
      <button className="play" onClick={play} disabled={state?.playing}
        title={state ? "Resume simulation" : "Step through the timeline date range"}>
        ▶ {state ? "Continue" : "Date simulation"}
      </button>
      {state && (
        <>
          <button onClick={pause} disabled={!state.playing} title="Pause at the current step">❚❚ Pause</button>
          <button onClick={stop} title="Stop simulation and show the full date range again">■ Stop</button>
          <select aria-label="Step" title="Step length" value={step} onChange={(e) => setStep(Number(e.target.value))}>
            {STEPS.map(([name, days]) => <option key={days} value={days}>every {name}</option>)}
          </select>
          <select aria-label="Speed" title="Speed" value={pace} onChange={(e) => setPace(Number(e.target.value))}>
            {SPEEDS.map(([name, ms]) => <option key={ms} value={ms}>{name}</option>)}
          </select>
          <output>{label(state)}</output>
        </>
      )}
    </div>
  );
}
