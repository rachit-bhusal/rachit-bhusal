"""Render the profile's public, rolling GitHub contribution calendar as a looping SVG."""
import json
from bisect import bisect_right
from math import atan2, degrees, hypot, sin
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = 'rachit-bhusal'
OUTPUT = Path(__file__).resolve().parents[1] / 'assets' / 'grid.svg'
COLORS = ['#ddbd8f', '#c78135', '#b75521', '#922f1d', '#4a1b12']


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.counts = {}
        self.tip = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td' and 'data-date' in attrs and 'data-level' in attrs:
            day = date.fromisoformat(attrs['data-date'])
            self.days[day] = (attrs['id'], int(attrs['data-level']))
        if tag == 'tool-tip':
            self.tip = attrs.get('for')

    def handle_endtag(self, tag):
        if tag == 'tool-tip':
            self.tip = None

    def handle_data(self, data):
        if self.tip and 'contribution' in data:
            count = data.split()[0].replace(',', '')
            self.counts[self.tip] = 0 if count == 'No' else int(count)

    def read(self):
        if not 365 <= len(self.days) <= 371:
            raise ValueError('Incomplete public calendar')
        start = min(self.days)
        cells = {}
        total = streak = best = active = 0
        for i, (day, (key, level)) in enumerate(sorted(self.days.items())):
            count = self.counts[key]
            if (day - start).days != i or bool(level) != bool(count) or not 0 <= level <= 4:
                raise ValueError(f'Unexpected calendar data on {day}')
            cells[divmod(i, 7)] = level
            total += count
            active += bool(count)
            streak = streak + 1 if count else 0
            best = max(best, streak)
        return cells, (total, active, best)


def trail(cells):
    """Travel out across the upper days and back through the lower days."""
    controls = []
    for outbound in [True, False]:
        cols = range(53) if outbound else reversed(range(53))
        for col in cols:
            rows = [r for r in range(7) if cells.get((col, r)) and (r <= 3) == outbound]
            # Allow the body to curl gradually between clusters of active dates.
            if not rows:
                if col % 3 != 1 or any(cells.get((k, r)) for k in [col-1, col+1]
                                       for r in range(7) if (r <= 3) == outbound):
                    continue
                rows = [(1.8 if outbound else 4.85) + 1.6 * sin(col * .51)]
            if len(rows) > 1:
                rows = [min(rows), max(rows)]
                if controls and abs(controls[-1][1] - (138+19*rows[-1])) < abs(controls[-1][1] - (138+19*rows[0])):
                    rows.reverse()
            for j, row in enumerate(rows):
                shift = (j-.5)*13 if len(rows) > 1 else 0
                x = 46 + 19*col + (shift if outbound else -shift)
                controls.append((x, 138 + 19*row))
        controls.append((1050 if outbound else 30, 200))

    # A periodic cubic B-spline has continuous heading through the loop seam.
    points = []
    for i in range(len(controls)):
        segment = [controls[(i+j) % len(controls)] for j in (-1, 0, 1, 2)]
        for k in range(12):
            t = k/12
            weights = [(1-t)**3, 4-6*t*t+3*t**3, 1+3*t+3*t*t-3*t**3, t**3]
            point = tuple(round(sum(w*p for w,p in zip(weights, coord))/6, 2)
                          for coord in zip(*segment))
            if not points or point != points[-1]:
                points.append(point)
    points.append(points[0])
    distance = [0]
    for (x, y), (a, b) in zip(points, points[1:]):
        distance.append(distance[-1] + hypot(x-a, y-b))
    return points, distance



def snake(cells):
    points, distance = trail(cells)
    length = distance[-1]
    speed = 141
    duration = length / speed
    phase = distance[next(i for i, (x, _) in enumerate(points) if x >= 545)]
    route = 'M' + ' '.join(f'{x},{y}' for x, y in points)
    defs = f'<path id="trail" d="{route}" fill="none"/>'
    grid = []
    for (col, row), level in cells.items():
        if not level:
            continue
        x, y = 46+19*col, 138+19*row
        idx = min(range(len(points)), key=lambda i: hypot(x-points[i][0], y-points[i][1]))
        delay = ((distance[idx]-phase) % length - length) / speed
        grid.append(f'<rect x="{x-7}" y="{y-7}" width="14" height="14" rx="3" '
                    f'fill="{COLORS[level]}" style="animation:bite {duration:.4f}s {delay:.4f}s linear infinite"/>')

    moving, still = [], []
    def part(name, back, scale=1):
        start = (phase-back) % length
        tag = f'<use xlink:href="#{name}" transform="scale({scale:.3f})"/>'
        moving.append(f'<g><animateMotion begin="{-start/speed:.5f}s" dur="{duration:.4f}s" '
                      f'rotate="auto" repeatCount="indefinite" calcMode="paced">'
                      f'<mpath xlink:href="#trail"/></animateMotion>{tag}</g>')
        i = bisect_right(distance, start)-1
        a, b = points[i]
        x, y = points[i+1]
        k = (start-distance[i])/(distance[i+1]-distance[i])
        angle = degrees(atan2(y-b, x-a))
        still.append(f'<g transform="translate({a+k*(x-a):.2f} {b+k*(y-b):.2f}) '
                     f'rotate({angle:.2f})">{tag}</g>')

    part('rattle', 263)
    for back in range(262, 2, -3):
        part('segment', back, min(1, .33+(262-back)/155, .68+back/150))
    for back in range(233, 20, -23):
        part('diamond', back, min(1, .42+(262-back)/148, .75+back/149))
    part('face', 0)
    body = '<g class="moving">' + ''.join(moving) + '</g><g class="still">' + ''.join(still) + '</g>'
    return defs, '\n'.join(grid), body


def brands():
    marks = [
        '<rect x="-16" y="-16" width="32" height="32" rx="2" fill="#763821"/>'
        '<path d="M-1 -2V9Q-1 15 -7 11L-8 10M12 1C10 -4 2 -1 5 4S16 7 11 12Q7 14 4 10" '
        'stroke="#ffdfaa" stroke-width="3" fill="none"/>',
        ''.join(f'<ellipse rx="20" ry="7.6" fill="none" stroke="#1b3b44" stroke-width="2" transform="rotate({a})"/>'
                for a in [0,60,120]) + '<circle r="3.9" fill="#1b3b44"/>',
        '<rect x="-14" y="-14" width="28" height="28" transform="rotate(45)" rx="3" fill="#9b382e"/>'
        '<path d="M-10 -11L7 6M-3 -4V9" stroke="#ffe1ae" stroke-width="2.5"/>'
        '<g fill="#ffe1ae"><circle cx="-3" cy="-4" r="3"/><circle cx="6" cy="5" r="3"/><circle cx="-3" cy="9" r="3"/></g>',
        '<path d="M0 -21C-1 -16 -21 -1 0 17Q20 3 0 -21Z" fill="#3a5131"/>'
        '<path d="M0 -21V17Q20 3 0 -21Z" fill="#637547"/><path d="M0 -10L2 20H-1Z" fill="#bd993f"/>',
        '<path d="M0 -20L17 -10V10L0 20 -17 10V-10Z" fill="#3d4b2a"/>'
        '<path d="M0 -20L-17 10 0 20 17 -10Z" fill="#7e7c43"/>'
        '<path d="M-17 -10L0 20 17 10Z" fill="#546533"/>',
    ]
    return ''.join(f'<g transform="translate({320+i*110} 52)"><use xlink:href="#rosette"/>'
                   f'<g style="animation:sway 4s -{i*.8}s ease-in-out infinite">{mark}</g></g>'
                   for i, mark in enumerate(marks))


def render(cells, scores):
    template = Path(__file__).with_name('board.svg').read_text(encoding='utf-8')
    font = json.loads(Path(__file__).with_name('lettering.json').read_text(encoding='utf-8'))
    defs, activity, body = snake(cells)
    names = ['CONTRIBUTIONS', 'ACTIVE DAYS', 'BEST STREAK']
    for char in sorted(set(''.join(names) + ''.join(map(str, scores))) - {' '}):
        defs += f'<path id="letter{char}" d="{font[char][1]}"/>'

    def label(text, cx, baseline, size, spacing, color):
        scale = size / 2048
        start = -(sum(font[c][0] for c in text) + spacing*(len(text)-1))/2
        result = [f'<g fill="{color}" transform="translate({cx} {baseline}) scale({scale} {-scale})">']
        for char in text:
            if char != ' ':
                result.append(f'<use xlink:href="#letter{char}" x="{start}"/>')
            start += font[char][0]+spacing
        return ''.join(result) + '</g>'

    stats = ''
    for i, (title, number) in enumerate(zip(names, scores)):
        x = 200+340*i
        stats += label(str(number), x, 351, 46, 70, '#ffdf9f')
        stats += label(title, x, 381, 20, 126, '#fff1d0')
    total, active, best = scores
    description = f'{total} contributions in the last year across {active} active days. Best streak of {best} days.'
    for key, value in [('description', description), ('defs', defs), ('brands', brands()),
                       ('activity', activity), ('snake', body), ('stats', stats)]:
        template = template.replace('{{' + key + '}}', value)
    return template



if __name__ == '__main__':
    request = Request(f'https://github.com/users/{USER}/contributions',
                      headers={'User-Agent':'public-profile-calendar'})
    calendar = Calendar()
    with urlopen(request, timeout=30) as response:
        calendar.feed(response.read().decode())
    cells, scores = calendar.read()
    svg = render(cells, scores)
    ElementTree.fromstring(svg)
    OUTPUT.write_text(svg, encoding='utf-8')
    print('Contributions, active days, best streak:', *scores)
