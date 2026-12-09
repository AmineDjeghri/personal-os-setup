"""One diagram model, shared SVG/HTML geometry, and optional browser-free rasterization."""

import html
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET

NS = "http://www.w3.org/2000/svg"
PALETTE = {
    "platform": ("#1d4ed8", "#eaf0ff", "#b9c9f5"),
    "cloud": ("#d97706", "#fff4e2", "#f2cf94"),
    "workload": ("#7c3aed", "#f3edff", "#cdb9f5"),
    "data": ("#0f8a6a", "#e8f7f2", "#a5d9c9"),
    "external": ("#6b7390", "#f0f1f7", "#d2d6e4"),
    "client": ("#2f54d4", "#eaf0ff", "#b9c9f5"),
}
KINDS = {"request": ("#2f54d4", False), "answer": ("#dc2626", False),
         "data": ("#6b7390", True)}
CONVERTERS = ("resvg", "rsvg-convert")


def fail(message):
    raise SystemExit("Diagram: " + message)


def fields(value, allowed, required, where):
    if not isinstance(value, dict):
        fail(f"{where} must be an object")
    unknown = value.keys() - set(allowed.split())
    missing = set(required.split()) - value.keys()
    if unknown or missing:
        fail(f"{where}: unknown fields {sorted(unknown)}, missing fields {sorted(missing)}")


def number(value, where, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum:
        fail(f"{where} must be a finite number >= {minimum}")
    return value


def text(value, where):
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        fail(f"{where} must be nonempty single-line text")
    return value


def bounds(item, width, height, where):
    for key in ("x", "y", "width", "height"):
        number(item[key], f"{where}.{key}", 1 if key in ("width", "height") else 0)
    if item['x'] + item['width'] > width or item['y'] + item['height'] > height:
        fail(f"{where} extends outside the {width}x{height} canvas")


def local_svg(directory, name):
    """Keep logo files local, passive, self-contained SVGs; preserve their real geometry."""
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        fail("icon must be a relative local SVG path")
    path = (directory / name).resolve()
    if not path.is_relative_to(directory.resolve()) or path.suffix.lower() != '.svg' or not path.is_file():
        fail(f"missing or unsafe icon: {name}")
    raw = path.read_text(encoding='utf-8')
    if '<!ENTITY' in raw.upper() or '<!DOCTYPE' in raw.upper():
        fail(f"icon contains a document/entity declaration: {name}")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        fail(f"invalid SVG icon {name}: {error}")
    if root.tag != f'{{{NS}}}svg':
        fail(f"icon is not an SVG: {name}")
    allowed = {'svg', 'g', 'defs', 'path', 'rect', 'circle', 'ellipse', 'line', 'polyline',
               'polygon', 'linearGradient', 'radialGradient', 'stop', 'clipPath', 'mask',
               'title', 'desc', 'use', 'symbol', 'style'}
    for element in root.iter():
        if element.tag.split('}')[-1] not in allowed:
            fail(f"unsupported SVG icon element in {name}: {element.tag}")
        for key, value in element.attrib.items():
            if key.lower().startswith('on') or (key.split('}')[-1] == 'href' and not value.startswith('#')):
                fail(f"active or external reference in icon {name}")
        content = ' '.join(element.attrib.values()) + ' ' + (element.text or '')
        urls = re.findall(r'url\(([^)]*)\)', content, re.I)
        if '@import' in content.lower() or any(not u.strip().strip("\"'").startswith('#') for u in urls):
            fail(f"external CSS reference in icon {name}")
    return root


def load(directory):
    try:
        spec = json.loads((directory / 'diagram.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        fail(str(error))
    fields(spec, 'version title subtitle width height zones nodes edges labels legend',
           'version title width height nodes edges', 'diagram')
    if type(spec['version']) is not int or spec['version'] != 1:
        fail('version must be 1')
    text(spec['title'], 'title')
    if 'subtitle' in spec:
        text(spec['subtitle'], 'subtitle')
    width = number(spec['width'], 'width', 1)
    height = number(spec['height'], 'height', 1)
    if type(width) is not int or type(height) is not int:
        fail('canvas width and height must be integers')
    # Bound accidental allocations before invoking a native renderer.
    if width > 16000 or height > 16000:
        fail('canvas dimensions must not exceed 16000')
    ids, boxes = set(), []
    for group in ('zones', 'nodes', 'edges', 'labels'):
        if not isinstance(spec.get(group, []), list):
            fail(group + ' must be a list')
    for group in ('zones', 'nodes'):
        for i, item in enumerate(spec.get(group, [])):
            where = f'{group}[{i}]'
            fields(item, 'id title caption x y width height color icon dashed',
                   'id title x y width height', where)
            ident = text(item['id'], where + '.id')
            if ident in ids:
                fail('duplicate id: ' + ident)
            ids.add(ident)
            text(item['title'], where + '.title')
            if 'caption' in item:
                text(item['caption'], where + '.caption')
            if item.get('color', 'platform') not in PALETTE:
                fail(where + ': unknown color')
            if 'dashed' in item and not isinstance(item['dashed'], bool):
                fail(where + '.dashed must be a boolean')
            bounds(item, width, height, where)
            if item.get('icon'):
                local_svg(directory, item['icon'])
            if group == 'nodes':
                if item['width'] < 180 or item['height'] < 90:
                    fail(where + ': cards need width >= 180 and height >= 90')
                for other in boxes:
                    if (item['x'] < other['x'] + other['width'] and other['x'] < item['x'] + item['width']
                        and item['y'] < other['y'] + other['height'] and other['y'] < item['y'] + item['height']):
                        fail(f"nodes overlap: {ident} and {other['id']}")
                boxes.append(item)
    badges = set()
    for i, edge in enumerate(spec['edges']):
        where = f'edges[{i}]'
        fields(edge, 'points kind badge', 'points kind', where)
        if edge['kind'] not in KINDS:
            fail(where + ': unknown kind')
        points = edge['points']
        if not isinstance(points, list) or len(points) < 2:
            fail(where + ': at least two points are required')
        for point in points:
            if not isinstance(point, list) or len(point) != 2:
                fail(where + ': each point must be [x, y]')
            if number(point[0], where) > width or number(point[1], where) > height:
                fail(where + ': point outside canvas')
        for a, b in zip(points, points[1:]):
            if a == b or (a[0] != b[0] and a[1] != b[1]):
                fail(where + ': segments must be nonzero, horizontal or vertical')
        def on_side(point, node):
            x, y = point
            return ((x in (node['x'], node['x'] + node['width']) and node['y'] <= y <= node['y'] + node['height'])
                    or (y in (node['y'], node['y'] + node['height']) and node['x'] <= x <= node['x'] + node['width']))
        if any(not any(on_side(point, n) for n in boxes) for point in (points[0], points[-1])):
            fail(where + ': endpoints must touch node sides')
        for a, b in zip(points, points[1:]):
            for n in boxes:
                left, top, right, bottom = n['x'], n['y'], n['x'] + n['width'], n['y'] + n['height']
                if ((a[1] == b[1] and top < a[1] < bottom and max(min(a[0], b[0]), left) < min(max(a[0], b[0]), right))
                    or (a[0] == b[0] and left < a[0] < right and max(min(a[1], b[1]), top) < min(max(a[1], b[1]), bottom))):
                    fail(where + ': edge crosses node ' + n['id'])
        if 'badge' in edge:
            badge = edge['badge']
            fields(badge, 'text x y', 'text x y', where + '.badge')
            label = text(badge['text'], where + '.badge.text')
            if label in badges:
                fail('duplicate badge: ' + label)
            badges.add(label)
            if not 22 <= number(badge['x'], where) <= width - 22 or not 22 <= number(badge['y'], where) <= height - 22:
                fail(where + ': badge outside canvas')
    for i, label in enumerate(spec.get('labels', [])):
        fields(label, 'text x y size', 'text x y', f'labels[{i}]')
        text(label['text'], 'label.text')
        if number(label['x'], 'label.x') >= width or number(label['y'], 'label.y') >= height:
            fail('label outside canvas')
        number(label.get('size', 22), 'label.size', 1)
    if 'legend' in spec:
        legend = spec['legend']
        fields(legend, 'x y', 'x y', 'legend')
        if number(legend['x'], 'legend.x') >= width or number(legend['y'], 'legend.y') + 50 > height:
            fail('legend outside canvas')
    return spec


def svg(spec, directory):
    """Generate the only visual layout; the HTML embeds this same SVG unchanged."""
    ET.register_namespace('', NS)
    def element(parent, tag, **attrs):
        return ET.SubElement(parent, f'{{{NS}}}{tag}', {k.replace('_', '-'): str(v) for k, v in attrs.items()})
    root = ET.Element(f'{{{NS}}}svg', {'width': str(spec['width']), 'height': str(spec['height']),
                      'viewBox': f"0 0 {spec['width']} {spec['height']}", 'role': 'img', 'aria-labelledby': 'diagram-title'})
    element(root, 'title', id='diagram-title').text = spec['title']
    element(root, 'rect', width=spec['width'], height=spec['height'], fill='#f7f8fc')
    def label(value, x, y, size=22, ink='#171a3b', bold=False):
        element(root, 'text', x=x, y=y, font_family='Arial, Helvetica, sans-serif', font_size=size,
                font_weight=700 if bold else 400, fill=ink).text = value
    def box(item, fill, stroke, radius=16):
        attrs = dict(x=item['x'], y=item['y'], width=item['width'], height=item['height'],
                     rx=radius, fill=fill, stroke=stroke, stroke_width=2)
        if item.get('dashed'):
            attrs['stroke_dasharray'] = '9 8'
        return element(root, 'rect', **attrs)
    icon_index = 0
    def icon(name, x, y, size):
        nonlocal icon_index
        icon_index += 1
        image = local_svg(directory, name)
        prefix = f'icon-{icon_index}-'
        ids = {e.attrib['id']: prefix + e.attrib['id'] for e in image.iter() if 'id' in e.attrib}
        for e in image.iter():
            for k, value in list(e.attrib.items()):
                if k == 'id':
                    e.set(k, ids[value])
                else:
                    for old, new in ids.items():
                        value = re.sub(r'url\(\s*[\"\']?#' + re.escape(old) + r'[\"\']?\s*\)', f'url(#{new})', value)
                        if k.split('}')[-1] == 'href' and value == '#' + old:
                            value = '#' + new
                    e.set(k, value)
            # Scoped CSS selectors are hard to isolate across embedded logos; reject rather than alter branding.
            if e.tag == f'{{{NS}}}style':
                fail(f'icon {name} uses a stylesheet; use an upstream SVG with presentation attributes')
        if 'viewBox' not in image.attrib:
            w, h = image.get('width', ''), image.get('height', '')
            if not re.fullmatch(r'\d+(?:\.\d+)?', w) or not re.fullmatch(r'\d+(?:\.\d+)?', h):
                fail(f'icon {name} needs a viewBox or numeric width/height')
            image.set('viewBox', f'0 0 {w} {h}')
        image.attrib.update(x=str(x), y=str(y), width=str(size), height=str(size))
        root.append(image)
    label(spec['title'], 32, 54, 36, bold=True)
    if spec.get('subtitle'):
        label(spec['subtitle'], 32, 91, 22, '#62697c')
    for zone in spec.get('zones', []):
        ink, fill, border = PALETTE[zone.get('color', 'platform')]
        box(zone, fill, border, 26)
        offset = 0
        if zone.get('icon'):
            icon(zone['icon'], zone['x'] + 22, zone['y'] + 14, 30)
            offset = 40
        label(zone['title'], zone['x'] + 24 + offset, zone['y'] + 37, 24, ink, True)
    for edge in spec['edges']:
        ink, dashed = KINDS[edge['kind']]
        attrs = dict(points=' '.join(f'{x},{y}' for x, y in edge['points']), fill='none',
                     stroke=ink, stroke_width=4, stroke_linejoin='round')
        if dashed:
            attrs['stroke_dasharray'] = '9 8'
        element(root, 'polyline', **attrs)
        a, b = edge['points'][-2:]
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        bx, by = b[0] - 15 * math.cos(angle), b[1] - 15 * math.sin(angle)
        points = [b, [bx - 7 * math.sin(angle), by + 7 * math.cos(angle)],
                  [bx + 7 * math.sin(angle), by - 7 * math.cos(angle)]]
        element(root, 'polygon', points=' '.join(f'{x:g},{y:g}' for x, y in points), fill=ink)
    for node in spec['nodes']:
        ink = PALETTE[node.get('color', 'platform')][0]
        x, y, w, h = (node[k] for k in ('x', 'y', 'width', 'height'))
        box(node, '#ffffff', ink)
        element(root, 'rect', x=x+2, y=y+14, width=7, height=h-28, rx=3, fill=ink)
        offset = 28
        if node.get('icon'):
            element(root, 'rect', x=x+24, y=y+(h-58)/2, width=58, height=58, rx=14, fill='#ffffff', stroke='#e3e6f0')
            icon(node['icon'], x+33, y+(h-40)/2, 40)
            offset = 100
        label(node['title'], x+offset, y+h/2+(9 if not node.get('caption') else -5), 29, bold=True)
        if node.get('caption'):
            label(node['caption'], x+offset, y+h/2+27, 21, '#62697c')
    for edge in spec['edges']:
        if 'badge' in edge:
            badge = edge['badge']; x, y = badge['x'], badge['y']
            element(root, 'circle', cx=x, cy=y, r=21, fill=KINDS[edge['kind']][0], stroke='white', stroke_width=3)
            element(root, 'text', x=x, y=y+8, text_anchor='middle', font_family='Arial, sans-serif', font_size=23,
                    font_weight=700, fill='white').text = badge['text']
    for item in spec.get('labels', []):
        label(item['text'], item['x'], item['y'], item.get('size', 22), '#62697c')
    if 'legend' in spec:
        x, y = spec['legend']['x'], spec['legend']['y']
        names = {'request': 'Request', 'answer': 'Answer', 'data': 'Lookup / data'}
        for kind in dict.fromkeys(e['kind'] for e in spec['edges']):
            ink, dashed = KINDS[kind]
            element(root, 'line', x1=x, y1=y+24, x2=x+50, y2=y+24, stroke=ink,
                    stroke_width=4, stroke_dasharray='9 8' if dashed else 'none')
            label(names[kind], x+64, y+31, 21)
            x += 245
        if x > spec['width'] + 10:
            fail('legend extends outside canvas; move it left or widen the canvas')
    return ET.tostring(root, encoding='unicode')


def build(directory):
    spec = load(directory)
    image = svg(spec, directory)
    (directory / 'diagram.svg').write_text(image + '\n', encoding='utf-8')
    page = ('<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<title>{html.escape(spec["title"])}</title>'
            f'<meta name="diagram-size" content="{spec["width"]}x{spec["height"]}">'
            '<style>html,body{margin:0;background:#f7f8fc}svg{display:block}</style>'
            '<!-- Generated from diagram.json; edit the JSON, then run diagram.py build. -->' + image + '</html>\n')
    (directory / 'index.html').write_text(page, encoding='utf-8')
    return spec


def available():
    found = {name: shutil.which(name) for name in CONVERTERS}
    return {key: value for key, value in found.items() if value}


def png_size(path):
    try:
        header = path.read_bytes()[:24]
    except OSError:
        fail('renderer produced no fresh PNG')
    if len(header) < 24 or header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR':
        fail('renderer produced an invalid PNG')
    return struct.unpack('>II', header[16:24])


def convert(renderer, executable, source, output, width, height):
    command = [executable, '--width', str(width), '--height', str(height)]
    if renderer == 'resvg':
        command += [str(source), str(output)]
    else:
        command += ['--output', str(output), str(source)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        fail(f'{renderer} failed: {error}; no automatic retry')
    if result.returncode:
        fail(f'{renderer} exited {result.returncode}: {result.stderr[-1000:]}; no automatic retry')
    if png_size(output) != (width, height):
        fail(f'{renderer} produced the wrong PNG dimensions')


def render(directory, output, renderer, executable, scale):
    spec = build(directory)
    width, height = spec['width'] * scale, spec['height'] * scale
    if width * height > 100_000_000:
        fail('scaled PNG exceeds 100 million pixels; reduce --scale or canvas size')
    with tempfile.TemporaryDirectory(prefix='diagram-svg-') as tmp:
        tmp = Path(tmp)
        probe = tmp / 'probe.svg'
        probe.write_text(f'<svg xmlns="{NS}" width="20" height="20"><rect width="20" height="20" fill="blue"/></svg>', encoding='utf-8')
        convert(renderer, executable, probe, tmp/'probe.png', 20, 20)
        fresh = tmp / 'diagram.png'
        convert(renderer, executable, directory/'diagram.svg', fresh, width, height)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(fresh.read_bytes())
    print(f'{output} ({width}x{height}px; {renderer}, no browser)')
