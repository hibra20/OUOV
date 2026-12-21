/** Run this async function in the page context after the large fixture has loaded.
 * It installs reproducible renderer/input probes without changing the app bundle.
 * Synthetic events measure application/paint work, not OS input latency or official INP.
 */
async () => {
  window.gridBenchmark?.destroy();
  const boot = window.__gridBoot ?? { commits: null, longTasks: [], events: [], loadEvents: [] };
  const nativeHit = document.elementFromPoint.bind(document);
  const nativeStack = document.elementsFromPoint.bind(document);
  const stats = { hitCalls: 0, hitMs: 0, stackCalls: 0, stackMs: 0 };
  document.elementFromPoint = (...args) => { const t = performance.now(); const r = nativeHit(...args); stats.hitCalls++; stats.hitMs += performance.now() - t; return r; };
  document.elementsFromPoint = (...args) => { const t = performance.now(); const r = nativeStack(...args); stats.stackCalls++; stats.stackMs += performance.now() - t; return r; };
  const frame = () => new Promise(requestAnimationFrame);
  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const summary = (values) => {
    const v = [...values].sort((a, b) => a - b), n = v.length;
    return { samples: n, p50_ms: v[Math.floor(n / 2)], p95_ms: v[Math.ceil(n * .95) - 1], p99_ms: v[Math.ceil(n * .99) - 1], max_ms: v[n - 1] };
  };
  let originalBox = document.querySelector('.map-canvas svg')?.getAttribute('data-full-view')?.split(/[\s,]+/).map(Number) ?? null;
  const configuration = () => ({
    viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio },
    canvas: box()?.getBoundingClientRect().toJSON(),
    viewbox: box()?.getAttribute('viewBox'),
    mode: document.querySelector('[role="radio"][aria-checked="true"]')?.textContent,
    overview_visible: document.querySelector('.map-overview > button')?.getAttribute('aria-expanded') === 'true',
    highlights: document.querySelector('#highlights')?.querySelectorAll('path').length,
    switches: [...document.querySelectorAll('label.check')].filter(e => /names|Outage|Decommissioning|Commissioning|Project\d/.test(e.textContent))
      .map(e => ({ name: e.textContent.trim(), checked: e.querySelector('input')?.checked })),
  });
  const result = { environment: { userAgent: navigator.userAgent, hardwareConcurrency: navigator.hardwareConcurrency,
      deviceMemoryGiB: navigator.deviceMemory, width: innerWidth, height: innerHeight, dpr: devicePixelRatio },
    method: 'Production OUOV bundle. Synthetic pointer events use native painted targets; drag pointer capture is disabled only during synthetic drags. rAF intervals measure main-thread scheduling, not guaranteed displayed FPS. Application auxiliary hit queries exclude the harness target lookup. JS heap excludes native SVG/GPU allocations.',
    phases: [] };
  try {
    const canvas = document.createElement('canvas'), gl = canvas.getContext('webgl');
    const extension = gl?.getExtension('WEBGL_debug_renderer_info');
    result.environment.gpu = extension ? gl.getParameter(extension.UNMASKED_RENDERER_WEBGL) : 'not exposed';
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
  } catch { result.environment.gpu = 'unavailable'; }
  const box = () => document.querySelector('.map-canvas svg');
  const writeBox = (svg, values) => {
    svg.dispatchEvent(new Event('map-before-viewport'));
    svg.setAttribute('viewBox', values.join(' '));
    const [x, y, w, h] = values;
    svg.dispatchEvent(new CustomEvent('map-viewport', { detail: { x, y, w, h } }));
  };
  let endInput;
  window.gridBenchmark = {
    result,
    async open() {
      const start = performance.now(), commits = boot.commits;
      const button = [...document.querySelectorAll('button')].find((b) => b.textContent.trim().startsWith('Open planning view'));
      if (!button) throw new Error('The preparation overview must be open.');
      result.manual_open_at_ms = start;
      const homeMetrics = { home_ready_ms: boot.homeReady, home_lcp_ms: boot.lcp, home_cls: boot.cls };
      button.click();
      while (!box()) await frame();
      result.map_dom_ready_ms = performance.now() - start;
      await frame(); await frame();
      result.map_two_frames_ms = performance.now() - start;
      result.open_commits = boot.commits === null ? null : boot.commits - commits;
      await delay(1200);
      const deadline = performance.now() + 15000;
      const mini = document.querySelector('.map-overview image');
      while (mini && !mini.getAttribute('href') && performance.now() < deadline) await frame();
      if (mini?.getAttribute('href')) {
        const preview = new Image(); preview.src = mini.getAttribute('href');
        await preview.decode();
        result.overview_bitmap_size = { width: preview.naturalWidth, height: preview.naturalHeight };
        result.overview_ready_ms = performance.now() - start;
      }
      await delay(500);
      const svg = box();
      originalBox = svg.getAttribute('data-full-view').split(/[\s,]+/).map(Number);
      writeBox(svg, originalBox);
      result.svg = { equipment_groups: svg.querySelectorAll('g[data-code]').length, nodes: svg.querySelectorAll('*').length,
        paths: svg.querySelectorAll('path').length, geometry_characters: [...svg.querySelectorAll('path')].reduce((n, p) => n + p.getAttribute('d').length, 0),
        source_viewbox: originalBox, canvas_width: svg.clientWidth, canvas_height: svg.clientHeight };
      result.boot = { ...homeMetrics, long_tasks: [...boot.longTasks],
        overview_loads: [...boot.loadEvents], js_heap_bytes: performance.memory?.usedJSHeapSize };
      return { map_dom_ready_ms: result.map_dom_ready_ms, map_two_frames_ms: result.map_two_frames_ms, svg: result.svg, boot: result.boot };
    },
    regional() {
      const svg = box(), shape = svg.querySelector('g[data-type="SK"][data-operator*="OSM country DE"] path');
      const point = shape.getPointAtLength(shape.getTotalLength() / 2);
      writeBox(svg, [point.x - originalBox[2] / 10, point.y - originalBox[3] / 10, originalBox[2] / 5, originalBox[3] / 5]);
      return svg.getAttribute('viewBox');
    },
    full() { writeBox(box(), originalBox); },
    async run(name, mode, frames = 120, burst = 1) {
      const svg = box();
      if (!svg) throw new Error('Map is not open.');
      const config = configuration();
      const screen = svg.getBoundingClientRect(), centre = { x: screen.left + screen.width / 2, y: screen.top + screen.height / 2 };
      const route = [], shape = svg.querySelector('g[data-type="SK"][data-operator*="OSM country DE"] path');
      if (mode === 'hover') {
        const length = shape.getTotalLength(), transform = shape.getScreenCTM();
        for (let i = 0; i < frames; i++) {
          const p = shape.getPointAtLength(length * ((i % 60) / 59));
          route.push(new DOMPoint(p.x, p.y).matrixTransform(transform));
        }
      }
      const initialBox = svg.getAttribute('viewBox');
      const capture = svg.setPointerCapture, held = svg.hasPointerCapture;
      if (mode === 'pan' || mode === 'pick') { svg.setPointerCapture = () => {}; svg.hasPointerCapture = () => false; }
      const start = performance.now(), before = { ...stats }, commits = boot.commits;
      let previous = await frame();
      const intervals = [];
      let heapPeak = performance.memory?.usedJSHeapSize ?? 0;
      if (mode === 'pan') svg.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, pointerId: 31, clientX: centre.x, clientY: centre.y }));
      try {
        for (let i = 0; i < frames; i++) {
          const now = await frame(); intervals.push(now - previous); previous = now;
          if (mode === 'hover' || mode === 'blank') {
            const p = mode === 'hover' ? route[i] : { x: screen.left + 20 + i % 3, y: screen.top + screen.height - 25 };
            const target = nativeHit(p.x, p.y) ?? svg;
            for (let j = 0; j < burst; j++) target.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse', clientX: p.x, clientY: p.y }));
          } else if (mode === 'zoom') {
            svg.dispatchEvent(new WheelEvent('wheel', { bubbles: true, cancelable: true, clientX: centre.x, clientY: centre.y, deltaY: i % 2 ? 10 : -10 }));
          } else if (mode === 'pan') {
            svg.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, buttons: 1, pointerId: 31,
              clientX: centre.x + Math.sin(i / 12) * 90, clientY: centre.y + Math.cos(i / 12) * 55 }));
          }
          heapPeak = Math.max(heapPeak, performance.memory?.usedJSHeapSize ?? 0);
        }
        if (mode === 'pan') svg.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0, pointerId: 31,
          clientX: centre.x + Math.sin((frames - 1) / 12) * 90, clientY: centre.y + Math.cos((frames - 1) / 12) * 55 }));
        await frame(); await frame(); await delay(1100); await frame(); await frame();
      } finally {
        if (mode === 'pan' || mode === 'pick') { svg.setPointerCapture = capture; svg.hasPointerCapture = held; }
      }
      const end = performance.now(), tasks = boot.longTasks.filter((t) => t.at >= start && t.at <= end);
      const report = { name, mode, configuration: config, frame_intervals: summary(intervals), measured_ms: end - start,
        intervals_over_16_7ms: intervals.filter((v) => v > 16.7).length,
        intervals_over_50ms: intervals.filter((v) => v > 50).length,
        long_tasks: tasks.length, longest_task_ms: Math.max(0, ...tasks.map((v) => v.duration)),
        react_commits: boot.commits === null ? null : boot.commits - commits,
        auxiliary_hit_calls: stats.hitCalls - before.hitCalls, auxiliary_hit_ms: stats.hitMs - before.hitMs,
        stack_calls: stats.stackCalls - before.stackCalls, stack_ms: stats.stackMs - before.stackMs,
        js_heap_peak_bytes: heapPeak };
      result.phases.push(report);
      if (mode === 'pan' || mode === 'zoom') writeBox(svg, initialBox.split(/[\s,]+/).map(Number));
      svg.dispatchEvent(new PointerEvent('pointerleave'));
      return report;
    },
    // Include the first input, inter-step pauses, idle commit, and restored labels.
    async navigation(mode) {
      const svg = box(), host = svg.closest('.map-canvas'), surface = svg.parentElement;
      const config = configuration(), bounds = host.getBoundingClientRect();
      const x = bounds.left + bounds.width / 2, y = bounds.top + bounds.height / 2;
      const button = dir => document.querySelector(`button[aria-label="Zoom ${dir}"]`);
      const mouse = (type, dx = 0, dy = 0) => svg.dispatchEvent(new PointerEvent(type, {
        bubbles: true, button: 0, buttons: type === 'pointerup' ? 0 : 1,
        pointerType: 'mouse', pointerId: 31, clientX: x + dx, clientY: y + dy,
      }));
      const wheel = dy => svg.dispatchEvent(new WheelEvent('wheel', {
        bubbles: true, cancelable: true, clientX: x, clientY: y, deltaY: dy,
      }));
      const capture = svg.setPointerCapture;
      let writes = 0, starts = 0;
      const observer = new MutationObserver(records => {
        for (const change of records) {
          if (change.attributeName === 'viewBox') writes++;
          else if (change.oldValue === null) starts++;
        }
      });
      observer.observe(svg, { attributes: true, attributeFilter: ['viewBox'] });
      observer.observe(surface, { attributes: true, attributeOldValue: true, attributeFilter: ['data-moving'] });
      if (mode === 'pan') svg.setPointerCapture = () => {};
      const intervals = [];
      let previous = await frame(), raf;
      const sample = now => {
        intervals.push(now - previous); previous = now; raf = requestAnimationFrame(sample);
      };
      raf = requestAnimationFrame(sample);
      const start = performance.now(), commits = boot.commits;
      let released;
      try {
        if (mode === 'pan') mouse('pointerdown');
        const spaced = ['wheel_steps', 'wheel_mouse', 'buttons'].includes(mode);
        for (let i = 0; i < (spaced ? 8 : 90); i++) {
          if (mode === 'pan') mouse('pointermove', Math.sin(i / 12) * 90, Math.cos(i / 12) * 55);
          else if (mode === 'buttons') button(i % 2 ? 'out' : 'in').click();
          else wheel((i % 2 ? 1 : -1) * (spaced ? 80 : 6));
          if (mode === 'wheel_mouse') {
            await frame(); mouse('pointermove', i + 1);
          }
          if (spaced && i < 7) await delay(240); else await frame();
        }
        if (mode === 'pan') mouse('pointerup', Math.sin(89 / 12) * 90, Math.cos(89 / 12) * 55);
        released = performance.now();
        await delay(1100); await frame(); await frame();
      } finally {
        cancelAnimationFrame(raf); observer.disconnect();
        if (mode === 'pan') svg.setPointerCapture = capture;
      }
      const end = performance.now();
      await delay(60); // allow the longtask observer to deliver boundary entries
      const tasks = boot.longTasks.filter(t => t.at >= start && t.at < end);
      const report = { mode, configuration: config, frame_intervals: summary(intervals),
        long_tasks: tasks.map(t => ({ offset_ms: t.at - start, duration_ms: t.duration })),
        release_ms: released - start, measured_ms: end - start, viewbox_writes: writes,
        preview_starts: starts, react_commits: boot.commits === null ? null : boot.commits - commits };
      result.phases.push(report);
      return report;
    },
    async startInput(mode) {
      const config = configuration(), intervals = [], start = await frame(), commits = boot.commits;
      let previous = start, raf;
      const sample = now => {
        intervals.push(now - previous); previous = now; raf = requestAnimationFrame(sample);
      };
      raf = requestAnimationFrame(sample);
      endInput = async () => {
        const release = performance.now();
        await delay(1100); await frame(); await frame();
        cancelAnimationFrame(raf);
        const end = performance.now();
        await delay(60);
        result.phases.push({ mode, configuration: config, frame_intervals: summary(intervals),
          release_ms: release - start, measured_ms: end - start,
          long_tasks: boot.longTasks.filter(t => t.at >= start && t.at < end)
            .map(t => ({ offset_ms: t.at - start, duration_ms: t.duration })),
          react_commits: boot.commits === null ? null : boot.commits - commits });
      };
    },
    endInput() { return endInput(); },
    async verifyNavigation() {
      const svg = box(), surface = svg.parentElement, host = surface.parentElement;
      const label = svg.querySelector('text[data-map-name="station"]');
      const toggle = document.querySelector('.map-names'), mini = document.querySelector('.map-overview > svg');
      const check = (condition, message) => { if (!condition) throw new Error(message); };
      const hidden = () => getComputedStyle(label).display === 'none' || getComputedStyle(surface).opacity === '0';
      const moving = () => surface.hasAttribute('data-moving');
      const rect = host.getBoundingClientRect(), x = Math.round(rect.left + rect.width * .42), y = Math.round(rect.top + rect.height * .61);
      const anchor = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM().inverse());
      const error = () => {
        const p = anchor.matrixTransform(svg.getScreenCTM());
        return Math.hypot(p.x - x, p.y - y);
      };
      const wheel = () => svg.dispatchEvent(new WheelEvent('wheel', { bubbles: true, cancelable: true, clientX: x, clientY: y, deltaY: -45 }));
      wheel(); await frame(); await frame();
      const during = error();
      check(moving() && hidden(), 'Wheel labels still rendered');
      await delay(240);
      svg.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: x+3, clientY: y }));
      check(moving() && hidden(), 'Mouse movement interrupted the wheel gesture');
      wheel(); await delay(1700); // names return in steps after the 700 ms rest
      const after = error();
      check(!moving() && !hidden() && Math.max(during, after) < .1, `Zoom anchor or idle restore failed: ${during} / ${after} px, moving=${moving()}, hidden=${hidden()}`);
      document.querySelector('button[aria-label="Zoom in"]').click(); await frame();
      check(moving() && hidden(), 'Button did not suppress labels');
      const mark = svg.querySelector('#highlights path');
      toggle.click(); await delay(950);
      const switches = [...document.querySelectorAll('label.check')].filter(e => /names/i.test(e.textContent));
      check(toggle.getAttribute('aria-pressed') === 'false' && hidden() && switches.every(e => !e.querySelector('input').checked), 'Manual visibility lost');
      check(mark && svg.querySelector('#highlights path') === mark, 'Name change rebuilt highlights');
      const saved = JSON.parse(localStorage.getItem('outage-visualisation.visibility.v1'));
      check(saved.stationNames === false && saved.lineNames === false, 'Names were not persisted');
      mini.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' })); await frame();
      check(moving() && hidden(), 'Overview key bypassed navigation');
      await delay(950); check(!moving() && hidden(), 'Overview overrode manual visibility');
      const circle = svg.querySelector('g[data-type="UA"][data-operator="OSM country DE"] circle');
      const station = circle.closest('g[data-code]'), cx = Number(circle.getAttribute('cx')), cy = Number(circle.getAttribute('cy'));
      const full = originalBox;
      writeBox(svg, [cx - full[2]/100, cy - full[3]/100, full[2]/50, full[3]/50]); await frame();
      document.querySelector('button[aria-label="Zoom in"]').click(); await delay(950);
      const p = new DOMPoint(cx, cy).matrixTransform(circle.getScreenCTM());
      circle.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: p.x, clientY: p.y }));
      await delay(250);
      const title = document.querySelector('.map-tooltip b').textContent;
      check(!document.querySelector('.map-tooltip').hidden && title === station.getAttribute('data-name'), 'Full station tooltip missing');
      const capture = svg.setPointerCapture;
      svg.setPointerCapture = () => {};
      try {
        for (const type of ['pointerdown', 'pointerup']) svg.dispatchEvent(new PointerEvent(type, { bubbles: true, button: 0, pointerId: 37, clientX: p.x, clientY: p.y }));
      } finally { svg.setPointerCapture = capture; }
      await frame();
      const choice = [...document.querySelectorAll('.map-picker [data-choice]')].find(e => e.querySelector('b').textContent === title && e.querySelector('small').textContent.includes(station.getAttribute('data-code')));
      if (choice) { choice.click(); await frame(); }
      check(svg.querySelector('#outage-visualisation-selection')?.childElementCount > 0, 'Selection failed');
      switches[0].querySelector('input').click(); await frame();
      check(toggle.getAttribute('aria-pressed') === 'mixed', 'Panel and button disagree');
      switches[1].querySelector('input').click(); await delay(1000);
      check(toggle.getAttribute('aria-pressed') === 'true' && !hidden(), 'Labels did not return');
      const r = mini.getBoundingClientRect(), captureMini = mini.setPointerCapture;
      mini.setPointerCapture = () => {};
      try {
        mini.dispatchEvent(new PointerEvent('pointerdown', { button: 0, pointerId: 38, clientX: r.left+r.width/2, clientY: r.top+r.height/2 }));
        await delay(850); check(moving() && hidden(), 'Overview drag ended while held');
        mini.dispatchEvent(new PointerEvent('pointerup', { button: 0, pointerId: 38, clientX: r.left+r.width/2+5, clientY: r.top+r.height/2 }));
      } finally { mini.setPointerCapture = captureMini; }
      await delay(1700); check(!moving() && !hidden(), 'Overview release did not restore labels');
      return result.navigation_checks = { preview_anchor_error_px: during, settled_anchor_error_px: after,
        selected_station: station.id, hover_title: title, panel_persistence_highlight_identity_overview: 'passed' };
    },
    async pick() {
      const svg = box(), capture = svg.setPointerCapture, held = svg.hasPointerCapture;
      const node = svg.querySelector('g[data-type="UA"][data-operator="OSM country DE"] circle');
      const p = new DOMPoint(Number(node.getAttribute('cx')), Number(node.getAttribute('cy'))).matrixTransform(node.getScreenCTM());
      const start = performance.now(), before = { ...stats };
      svg.setPointerCapture = () => {}; svg.hasPointerCapture = () => false;
      try {
        for (const type of ['pointerdown', 'pointerup']) svg.dispatchEvent(new PointerEvent(type, { bubbles: true, button: 0, pointerId: 37, clientX: p.x, clientY: p.y }));
        await frame(); await frame();
      } finally { svg.setPointerCapture = capture; svg.hasPointerCapture = held; }
      const report = { configuration: configuration(), to_two_frames_ms: performance.now() - start, candidates: document.querySelectorAll('.map-picker [data-choice]').length,
        stack_calls: stats.stackCalls - before.stackCalls, stack_ms: stats.stackMs - before.stackMs };
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      result.pick = report;
      return report;
    },
    async settle() {
      const svg = box();
      const circle = svg.querySelector('g[data-type="UA"][data-operator="OSM country DE"] circle');
      const p = new DOMPoint(Number(circle.getAttribute('cx')), Number(circle.getAttribute('cy'))).matrixTransform(circle.getScreenCTM());
      const target = nativeHit(p.x, p.y);
      const start = performance.now();
      target.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse', clientX: p.x, clientY: p.y }));
      while (document.querySelector('.map-tooltip').hidden && performance.now() - start < 2000) await frame();
      result.settled_hover = { configuration: configuration(), to_visible_ms: performance.now() - start,
        visible: !document.querySelector('.map-tooltip').hidden, text: document.querySelector('.map-tooltip').textContent };
      svg.dispatchEvent(new PointerEvent('pointerleave'));
      return result.settled_hover;
    },
    collect() {
      result.resources = performance.getEntriesByType('resource').map((e) => ({ path: new URL(e.name).pathname,
        duration_ms: e.duration, encoded_bytes: e.encodedBodySize, decoded_bytes: e.decodedBodySize }));
      result.observed_interactions = boot.events;
      result.navigation = performance.getEntriesByType('navigation').map((e) => ({ ttfb_ms: e.responseStart, load_ms: e.loadEventEnd }));
      result.js_heap_bytes = performance.memory?.usedJSHeapSize;
      return result;
    },
    destroy() { document.elementFromPoint = nativeHit; document.elementsFromPoint = nativeStack; },
  };
  return { installed: true, environment: result.environment };
}
