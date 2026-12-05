"""Paint order for the equipment containers of a schematic grid map."""
import re
import xml.etree.ElementTree as ET

_LAYER_ORDER = {
    'highlights': 0,
    'lines52': 10, 'leitungen52': 10,
    'lines110': 20, 'leitungen110': 20,
    'lines220': 30, 'leitungen220': 30, 'circuits': 30,
    'lines380': 40, 'leitungen380': 40,
    'crossings': 45,
    'stations110': 50, 'werke110': 50,
    'stations220': 60, 'werke220': 60,
    'stations380': 70, 'werke380': 70, 'stations': 70,
    'stationframes': 80, 'werkeframe': 80,
    'largeequipment': 90, 'grossgeraete': 90,
    'labels': 100,
}


def _key(value: str) -> str:
    value = value.casefold().replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue')
    return re.sub(r'[^a-z0-9]', '', value)


def arrange(root: ET.Element, elements: dict) -> None:
    """Sort sibling layers, retaining object identity, containment and local geometry."""
    def rank(node):
        for attribute in ('data-layer', 'id', 'data-name'):
            value = _key(node.get(attribute, ''))
            if value in _LAYER_ORDER:
                return _LAYER_ORDER[value]
        equipment = elements.get(node.get('id'))
        if equipment:
            if equipment.type == 'SK':
                return {380: 40, 220: 30, 110: 20, 52: 10}.get(equipment.voltage)
            if equipment.type == 'UA':
                return {380: 70, 220: 60, 110: 50}.get(equipment.voltage)
            if equipment.type == 'TR':
                return 90
            if equipment.type == 'SS':
                return {380: 70, 220: 60, 110: 50}.get(equipment.voltage)
        return None
    for parent in root.iter():
        children = list(parent)
        positions = [i for i, node in enumerate(children) if node.tag.rsplit('}', 1)[-1] == 'g' and rank(node) is not None]
        ordered = sorted((children[i] for i in positions), key=rank)
        for i, node in zip(positions, ordered):
            children[i] = node
        if positions:
            parent[:] = children


def crossings(root: ET.Element, elements: dict) -> list[tuple[ET.Element, str]]:
    """A 380/220 crossing always hops with the 380-kV line, irrespective of source order.
    Returns the crossings that cannot be understood, with the reason."""
    wrong: list[tuple[ET.Element, str]] = []
    nodes = {node.get('id'): node for node in root.iter() if node.get('id')}
    colours: dict[str, str] = {}  # of the upper element, looked up once
    for node in root.iter():
        if 'crossing' not in node.get('class', '').split():
            continue
        over, under = node.get('data-over', ''), node.get('data-under', '')
        if over not in elements or under not in elements or over == under:
            wrong.append((node, f"Kreuzung {node.get('id') or node.get('transform', '')!r}: data-over={over!r} und data-under={under!r} müssen zwei vorhandene, unterschiedliche Betriebsmittel-IDs sein."))
            continue
        if elements[over].type not in ('SK', 'SKZ', 'BEIN') or elements[under].type not in ('SK', 'SKZ', 'BEIN'):
            wrong.append((node, 'data-over und data-under einer Kreuzung müssen auf Leitungen, Beine oder Abschnitte verweisen.'))
            continue
        if elements[over].voltage != 220 or elements[under].voltage != 380:
            continue
        node.set('data-over', under)
        node.set('data-under', over)
        node.set('transform', (node.get('transform', '') + ' rotate(90)').strip())
        upper = nodes[under]
        def strokes(shape):
            role = ' '.join(shape.get(k, '') for k in ('id', 'class', 'data-name', 'data-role')).casefold()
            if 'shadow' in role or 'schatten' in role:
                return
            stroke = shape.get('stroke', '').strip()
            if stroke.casefold().replace(' ', '') not in ('', 'none', 'transparent', 'white', '#fff', '#ffffff', 'rgb(255,255,255)'):
                yield stroke
            for child in shape:
                yield from strokes(child)
        if under not in colours:
            colours[under] = next(strokes(upper), '#D62027')
        colour = colours[under]
        for shape in node.iter():
            if shape.tag.rsplit('}', 1)[-1] in ('path', 'line', 'polyline'):
                shape.set('stroke', colour)
    return wrong
