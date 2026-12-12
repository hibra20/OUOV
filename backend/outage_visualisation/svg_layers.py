"""Paint order for the equipment containers of a schematic grid map."""
import re
import xml.etree.ElementTree as ET

_LAYER_ORDER = {
    'highlights': 0,
    'lines52': 10, 'leitungen52': 10,
    'lines110': 20, 'leitungen110': 20,
    'lines220': 30, 'leitungen220': 30, 'circuits': 30,
    'lines380': 40, 'leitungen380': 40,
    'stations52': 48, 'werke52': 48,
    'stations110': 50, 'werke110': 50,
    'stations220': 60, 'werke220': 60,
    'stations380': 70, 'werke380': 70, 'stations': 70,
    'stationframes': 80, 'werkeframe': 80,
    'largeequipment': 90, 'grossgeraete': 90,
    'labels': 100,
}


def layer_key(value: str) -> str:
    """A layer name without spelling differences: “Station frames”, Station_frames and stationframes are one."""
    value = value.casefold().replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue')
    return re.sub(r'[^a-z0-9]', '', value)


def arrange(root: ET.Element, elements: dict) -> None:
    """Sort sibling layers, retaining object identity, containment and local geometry."""
    def rank(node):
        for attribute in ('data-layer', 'id', 'data-name'):
            value = layer_key(node.get(attribute, ''))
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


def is_hop(attributes) -> bool:
    """A symbol older maps drew where one line jumps over another. Lines now simply cross,
    and the 380-kV layer lies on top."""
    return 'crossing' in attributes.get('class', '').split() and not attributes.get('data-type')


def drop_hops(root: ET.Element) -> None:
    for parent in list(root.iter()):
        kept = [node for node in parent if not is_hop(node)]
        if len(kept) != len(parent):
            parent[:] = kept
