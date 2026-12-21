const SELECTION = 'outage-visualisation-selection';
const HOVER = 'outage-visualisation-hover';

/** A separate, noninteractive paint layer keeps label layout out of both ends of a
 * drag. Its SVG is isolated so fragment references resolve to its own definitions. */
export function createPanPreview(svg: SVGSVGElement, surface: HTMLElement) {
  const layer = document.createElement('div');
  layer.className = 'map-pan-preview';
  layer.inert = true;
  layer.setAttribute('aria-hidden', 'true');
  const shadow = layer.attachShadow({ mode: 'closed' });
  const css = document.createElement('style');
  css.textContent = 'svg { width:100%; height:100%; display:block; overflow:visible }';
  shadow.append(css);
  surface.after(layer);

  let drawing: SVGSVGElement | null = null;
  let timer = 0;
  let selection: Element | null = null;
  const syncSelection = () => {
    const source = svg.querySelector('#' + SELECTION);
    if (source && selection) selection.replaceChildren(...Array.from(source.children, child => child.cloneNode(true)));
  };
  const cancel = () => {
    clearTimeout(timer);
    surface.removeAttribute('data-pan-preview');
    drawing?.remove();
    drawing = null;
    selection = null;
  };
  const rebuild = () => {
    cancel();
    // Coalesce scene/filter changes and yield between batches of immutable geometry.
    timer = window.setTimeout(() => {
      const copy = svg.cloneNode(false) as SVGSVGElement;
      const stack: { next: Element | null; parent: Element }[] = [{ next: svg.firstElementChild, parent: copy }];
      let selectionLayer: Element | null = null;
      const batch = () => {
        const deadline = performance.now() + 4;
        while (stack.length && performance.now() < deadline) {
          const top = stack[stack.length - 1], node = top.next;
          if (!node) { stack.pop(); continue; }
          top.next = node.nextElementSibling;
          if (node.hasAttribute('data-map-name') || node.id === HOVER || node.localName === 'desc' || node.localName === 'title') continue;
          // The sanitized format has no use elements or embedded styles. Groups
          // carrying only equipment identity have no effect on painting.
          const plain = node.localName === 'g' && node.id !== SELECTION &&
            node.getAttributeNames().every(name => name === 'id' || name.startsWith('data-'));
          const target = plain ? top.parent : top.parent.appendChild(node.cloneNode(false) as Element);
          if (node.id === SELECTION) { selectionLayer = target; continue; }
          if (node.firstElementChild) stack.push({ next: node.firstElementChild, parent: target });
        }
        if (stack.length) timer = window.setTimeout(batch, 0);
        else {
          drawing = copy;
          selection = selectionLayer;
          syncSelection();
          shadow.appendChild(copy);
        }
      };
      batch();
    }, 250);
  };
  const begin = () => {
    if (!drawing) return false;
    const box = svg.getAttribute('viewBox')!;
    if (drawing.getAttribute('viewBox') !== box) drawing.setAttribute('viewBox', box);
    surface.setAttribute('data-pan-preview', '');
    return true;
  };
  return { layer, rebuild, syncSelection, begin, destroy() { cancel(); layer.remove(); } };
}
