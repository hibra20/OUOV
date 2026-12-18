/** Inject before application scripts when collecting load and React commit metrics. */
(() => {
  const boot = window.__gridBoot = { start: performance.now(), homeReady: null, commits: 0,
    renderers: 0, lcp: null, cls: 0, longTasks: [], events: [], loadEvents: [] };
  // Use an isolated browser context without a React DevTools extension.
  if (!window.__REACT_DEVTOOLS_GLOBAL_HOOK__) window.__REACT_DEVTOOLS_GLOBAL_HOOK__ = {
    supportsFiber: true, renderers: new Map(),
    inject(renderer) { const id = ++boot.renderers; this.renderers.set(id, renderer); return id; },
    onCommitFiberRoot() { boot.commits++; },
    onCommitFiberUnmount() {}, onScheduleFiberRoot() {},
  };
  else boot.commits = null;
  const observe = (type, handle, options = {}) => {
    if (PerformanceObserver.supportedEntryTypes.includes(type)) {
      const observer = new PerformanceObserver(list => list.getEntries().forEach(handle));
      observer.observe({ type, buffered: true, ...options });
    }
  };
  observe('largest-contentful-paint', e => { boot.lcp = e.startTime; });
  observe('layout-shift', e => { if (!e.hadRecentInput) boot.cls += e.value; });
  observe('longtask', e => boot.longTasks.push({ at: e.startTime, duration: e.duration }));
  observe('event', e => boot.events.push({ type: e.name, duration: e.duration }), { durationThreshold: 16 });
  document.addEventListener('load', event => {
    if (event.target instanceof SVGImageElement) boot.loadEvents.push({ tag: 'SVG image', at: performance.now() });
  }, true);
  const ready = new MutationObserver(() => {
    if ([...document.querySelectorAll('button')].some(b => b.textContent.trim().startsWith('Open planning view'))) {
      boot.homeReady = performance.now(); ready.disconnect();
    }
  });
  ready.observe(document, { childList: true, subtree: true });
})();
