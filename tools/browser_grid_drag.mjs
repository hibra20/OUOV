/** Run against an open production map with the gridBenchmark page probes installed.
 * send is a Chrome DevTools Protocol session attached to the page. */
export async function sustainedDrags(send) {
  const page = async expression => {
    const reply = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.exception?.description);
    return reply.result.value;
  };
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const mouse = (type, x, y, extra) => send('Input.dispatchMouseEvent', { type, x, y, ...extra });
  for (const region of ['full', 'regional']) {
    await page(`gridBenchmark.${region}()`);
    await wait(1000);
    const rect = await page("document.querySelector('.map-canvas').getBoundingClientRect().toJSON()");
    // Three successive drags. Each crosses the old drawing margin twice.
    const dx = Math.round(rect.width * .68), dy = Math.round(rect.height * .45);
    const left = Math.round(rect.left + rect.width * .14), top = Math.round(rect.top + rect.height * .18);
    await page(`gridBenchmark.startInput('drag_${region}')`);
    for (const direction of [1, -1, 1]) {
      const x = direction === 1 ? left : left + dx, y = direction === 1 ? top : top + dy;
      await mouse('mouseMoved', x, y);
      await mouse('mousePressed', x, y, { button: 'left', buttons: 1, clickCount: 1 });
      for (let i = 1; i <= 55; i++) {
        await mouse('mouseMoved', x + Math.round(direction * dx*i/55), y + Math.round(direction * dy*i/55), {buttons: 1});
        await wait(9);
      }
      await mouse('mouseReleased', x + direction*dx, y + direction*dy, {button: 'left', clickCount: 1});
      await wait(850);
    }
    await page('gridBenchmark.endInput()');
  }
}
