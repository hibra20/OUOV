/** Browser-routed input including Chrome hit testing and pointer capture.
 * send(method, params) is a CDP function attached to the benchmark page target.
 * Install browser_grid_boot.js and open the map with gridBenchmark.open() first. */
export async function nativeNavigation(send) {
  const page = async expression => {
    const reply = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.exception?.description ?? reply.exceptionDetails.text);
    return reply.result.value;
  };
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, ...extra });
  for (const mode of ['native_wheel_mouse', 'native_buttons', 'native_pan']) {
    await page('gridBenchmark.full()');
    await delay(1100);
    const targets = await page(`['.map-canvas', '[aria-label="Zoom in"]', '[aria-label="Zoom out"]'].map(selector => {
      const r = document.querySelector(selector).getBoundingClientRect();
      return [Math.round(r.left+r.width/2), Math.round(r.top+r.height/2)];
    })`);
    const [x, y] = targets[0];
    await page(`gridBenchmark.startInput('${mode}')`);
    if (mode === 'native_wheel_mouse') {
      for (let i = 0; i < 8; i++) {
        await mouse('mouseWheel', x+i, y, { deltaX: 0, deltaY: i < 4 ? -80 : 80 });
        await mouse('mouseMoved', x+i+1, y+1);
        if (i < 7) await delay(240);
      }
    } else if (mode === 'native_buttons') {
      for (let i = 0; i < 8; i++) {
        const [bx, by] = targets[i < 4 ? 1 : 2];
        await mouse('mousePressed', bx, by, { button: 'left', buttons: 1, clickCount: 1 });
        await mouse('mouseReleased', bx, by, { button: 'left', clickCount: 1 });
        if (i < 7) await delay(160);
      }
    } else {
      await mouse('mousePressed', x, y, { button: 'left', buttons: 1, clickCount: 1 });
      for (let i = 1; i <= 50; i++) {
        await mouse('mouseMoved', x+i*2, y+i, { buttons: 1 });
        await delay(12);
      }
      await mouse('mouseReleased', x+100, y+50, { button: 'left', clickCount: 1 });
    }
    await page('gridBenchmark.endInput()');
  }
}
