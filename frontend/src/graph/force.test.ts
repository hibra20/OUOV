import { describe, expect, it } from 'vitest';
import { force } from './force';

const distance = (p: Float64Array, a: number, b: number) => Math.hypot(p[2 * a] - p[2 * b], p[2 * a + 1] - p[2 * b + 1]);

describe('free arrangement', () => {
  it('pulls linked vertices together, pushes others apart and comes to rest', () => {
    const run = force(Float64Array.from([0, 0, 0, 0, 0, 0, 500, 500]), [[0, 1], [2, 3]]);
    let steps = 0;
    while (run.step() && steps < 2000) steps++;
    expect(steps).toBeLessThan(2000);
    expect([...run.places].every(Number.isFinite)).toBe(true);
    expect(distance(run.places, 0, 1)).toBeGreaterThan(5); // they started on one point
    expect(distance(run.places, 0, 1)).toBeLessThan(distance(run.places, 0, 2));
  });

  it('copes with many vertices on one spot', () => {
    const run = force(new Float64Array(4000), []);
    for (let n = 0; n < 5; n++) run.step();
    expect([...run.places].every(Number.isFinite)).toBe(true);
  });
});
