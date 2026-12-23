"""Render the profile's public, rolling GitHub contribution calendar as a looping SVG."""
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = 'rachit-bhusal'
OUTPUT = Path(__file__).resolve().parents[1] / 'assets' / 'grid.svg'
COLORS = ['#222346', '#8647ef', '#d654ef', '#ff519b', '#ff9968']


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


def route(cells):
    # Cross active squares in column order, then return along the bottom edge.
    path = [(-1, 3)]
    x, y = path[0]
    turns = [2, 5, 3, 1, 4, 2, 0, 3, 5]
    for col in range(53):
        rows = [row for row in range(7) if cells.get((col, row))]
        if rows and abs(y - rows[0]) > abs(y - rows[-1]):
            rows.reverse()
        if not rows and col % 4 == 1:
            rows = [turns[(col // 4) % len(turns)]]
        for row in rows:
            while x < col:
                x += 1
                path.append((x, y))
            while y != row:
                y += 1 if y < row else -1
                path.append((x, y))
    path.extend((i, y) for i in range(x + 1, 54))
    path.extend((53, i) for i in range(y + 1, 8))
    path.extend((i, 7) for i in range(52, -2, -1))
    path.extend((-1, i) for i in range(6, 2, -1))
    return path


def snake(cells):
    points = route(cells)
    # Use the same phase for the bite and the head.
    period = len(points) - 1
    phase = next(i for i, (x, _) in enumerate(points) if x == 20)
    duration = period * .108
    styles = ['@keyframes run{']
    eaten = {}
    for t, (x, y) in enumerate(points):
        styles.append(f'{100*t/period:.4f}%{{transform:translate({46+x*19}px,{30+y*19}px)}}')
        if cells.get((x, y)):
            eaten[(x, y)] = (t - phase) % period
    styles += ['}', '@keyframes bite{0%,100%{opacity:1}0.1%,10%{opacity:0}13%{opacity:1}}',
               '@keyframes pulse{50%{opacity:.62}}',
               '@media(prefers-reduced-motion:reduce){*{animation:none!important}}']
    grid = []
    for (x, y), level in cells.items():
        if not level:
            continue
        delay = (eaten[x, y] - period) * .108
        grid.append(f'<rect x="{39+x*19}" y="{23+y*19}" width="14" height="14" rx="3" '
                    f'fill="{COLORS[level]}" style="animation:bite {duration:.3f}s {delay:.3f}s linear infinite"/>')
    body = []
    palette = ['#a2ffff', '#4efff5', '#3bf2ff', '#3adaff', '#42b2ff', '#528aff',
               '#716aff', '#935afa', '#b859f7', '#d75aec', '#f84dbe', '#ff4598']
    for i in reversed(range(len(palette))):
        size = 9 if i == 0 else min(8, 16-i)
        x, y = points[phase-i]
        body.append(f'<g style="transform:translate({46+x*19}px,{30+y*19}px);'
                    f'animation:run {duration:.3f}s {(i-phase)*.108:.3f}s linear infinite">'
                    f'<rect x="{-size}" y="{-size}" width="{2*size}" height="{2*size}" '
                    f'rx="4" fill="{palette[i]}"/>')
        if not i:
            body.append('<path d="M-5 -4h3v5h-3zM2 -4h3v5H2z" fill="#0b1027"/>')
        body.append('</g>')
    return ''.join(styles), ''.join(grid), ''.join(body)


# Pixel glyphs keep the scoreboard consistent in GitHub's image proxy.
FONT = {
    'A':'0e11111f111111','B':'1e11111e11111e','C':'0f10101010100f',
    'D':'1e11111111111e','E':'1f10101e10101f','I':'1f04040404041f',
    'K':'11121418141211','N':'11191515151311','O':'0e11111111110e',
    'R':'1e11111e141211','S':'0f10100e01011e','T':'1f040404040404',
    'U':'1111111111110e','V':'11111111110a04','Y':'11110a04040404',
    '0':'0e11131519110e','1':'040c040404040e','2':'1e01010e10101f',
    '3':'1e01010e01011e','4':'02060a121f0202','5':'1f10101e01011e',
    '6':'0e10101e11110e','7':'1f010204080808','8':'0e11110e11110e',
    '9':'0e11110f01010e',' ':'00000000000000',
}


def label(text, cx, y, scale, color):
    parts = []
    for i, char in enumerate(text):
        for row, bits in enumerate(bytes.fromhex(FONT[char])):
            for j in range(5):
                if bits & (16 >> j):
                    parts.append(f'M{6*i+j} {row}h1v1h-1z')
    left = cx - (6*len(text)-1)*scale/2
    return f'<path transform="translate({left} {y}) scale({scale})" fill="{color}" d="{"".join(parts)}"/>'


def render(cells, scores):
    styles, grid, body = snake(cells)
    total, active, best = scores
    parts = [f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="284" viewBox="0 0 1080 284">
<title>GitHub activity over the last year</title>
<desc>{total} contributions across {active} active days. Best streak of {best} days.</desc>
<style>{styles}</style>
<defs>
<pattern id="cells" x="39" y="23" width="19" height="19" patternUnits="userSpaceOnUse">
<rect width="14" height="14" rx="3" fill="{COLORS[0]}"/>
</pattern>
<linearGradient id="rail"><stop stop-color="#fb54a6"/><stop offset=".5" stop-color="#9159ff"/><stop offset="1" stop-color="#33e5ff"/></linearGradient>
</defs>
<rect width="1080" height="284" rx="12" fill="#0b0d20"/>
<rect x="39" y="23" width="1007" height="133" fill="url(#cells)"/>
{grid}
{body}
<path d="M16 187H290l9 -8h482l9 8h274" fill="none" stroke="#383254" stroke-width="2"/>
<path d="M370 203v60m340 0v-60" stroke="#303051" stroke-width="2"/>
<path d="M465 179h150" stroke="url(#rail)" stroke-width="3"/>
"""]
    icons = [
        'M5 0h5v2H9v2H8v1h4v2h-2v2H8v2H6v2H4v-3h1V8H0V6h2V4h1V2h2Z',
        'M1 2h1V1h3v1h1v1h1V2h1V1h3v1h1v1h1v4h-1v1h-1v1h-1v1H9v1H8v1H7v1H6v-1H5v-1H4v-1H3V9H2V8H1V7H0V3h1Z',
        'M3 0h7v1h3v4h-1v1h-2v1H9v1H8v1H7v2h3v2H3v-2h3V9H5V8H4V7H3V6H1V5H0V1h3ZM1 2v2h1v1h1V2ZM10 2v3h1V4h1V2Z',
    ]
    for i, (name, value, color) in enumerate(zip(
            ['CONTRIBUTIONS','ACTIVE DAYS','BEST STREAK'], scores,
            ['#59eeff','#ff5599','#ffd269'])):
        cx = 200 + i*340
        start = cx - (len(str(value))*30+48)/2
        parts.append(f'<path transform="translate({start} 201) scale(2.6)" fill-rule="evenodd" '
                     f'fill="{color}" d="{icons[i]}" style="animation:pulse 2.4s -{i*.6}s infinite"/>')
        parts.append(label(str(value), cx+24, 201, 5, '#f4f5ff'))
        parts.append(label(name, cx, 248, 2.4, '#bbbfe6'))
    parts.append('</svg>')
    return '\n'.join(parts)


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
