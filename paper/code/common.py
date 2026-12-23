"""
common.py -- paths, figure style and the number-macro writer shared by the report scripts.

Every input is a public download except Compustat (WRDS). Point the environment variables at
your copies; the defaults are the layout described in paper/README.md.

    PAD_DIR      the six drop-in parquet files (release 2026.04-dropin)      default: outputs/
    PAD_ALL_DIR  the "all" version (built by code/03-05, not released)        default: outputs/all/
    LINK_DIR     pad_transactions_gvkey.csv[.zip], pad_transactions_long.csv[.zip],
                 pad_name_gvkey_map.csv[.zip] (gvkey link, release v2.1)      default: paper/data/link/
    G_PATENT     PatentsView g_patent.tsv.zip                                 default: paper/data/
    KPSS         KPSS_2024.dta (Kogan, Papanikolaou, Seru, Stoffman)          default: paper/data/
    COMPUSTAT    compustat_funda.dta from code/00_get_compustat.do            default: paper/data/
"""

from __future__ import annotations

import os

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

PAPER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(PAPER)
DATA = os.path.join(PAPER, 'data')
FIG = os.path.join(PAPER, 'figures')
TAB = os.path.join(PAPER, 'tables')
NUM = os.path.join(PAPER, 'numbers')
for _d in (FIG, TAB, NUM):
    os.makedirs(_d, exist_ok=True)

PAD_DIR = os.environ.get('PAD_DIR', os.path.join(REPO, 'outputs'))
PAD_ALL_DIR = os.environ.get('PAD_ALL_DIR', os.path.join(PAD_DIR, 'all'))
LINK_DIR = os.environ.get('LINK_DIR', os.path.join(DATA, 'link'))
G_PATENT = os.environ.get('G_PATENT', os.path.join(DATA, 'g_patent.tsv.zip'))
KPSS = os.environ.get('KPSS', os.path.join(DATA, 'KPSS_2024.dta'))
COMPUSTAT = os.environ.get('COMPUSTAT', os.path.join(DATA, 'compustat_funda.dta'))
VALIDATION = os.path.join(REPO, 'outputs', 'validation')

FIRST_YEAR, LAST_YEAR = 1980, 2025   # the report covers recordings in these calendar years


def pad(table: str, universe: str = 'published') -> str:
    d = PAD_DIR if universe == 'published' else PAD_ALL_DIR
    return os.path.join(d, f'{table}.parquet')


def link(name: str) -> str:
    """Path of a gvkey-link release file, zipped or not."""
    for ext in ('.csv', '.csv.zip'):
        p = os.path.join(LINK_DIR, name + ext)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f'{name}.csv(.zip) not in {LINK_DIR}')


def within_group():
    """Polars flag for pad_transactions_gvkey: a transfer inside one corporate group, not a sale.

    True if some buyer and some seller share a gvkey or an ultimate-owner gvkey on the recording
    date. Both sides must be LISTED, so transfers inside private groups, and those the link gets
    wrong, are not caught. The release files keep these rows; 03 and 04 drop them.
    """
    import polars as pl

    def shared(a: str, b: str):
        return (pl.col(a).str.split('|').list.set_intersection(pl.col(b).str.split('|'))
                .list.len() > 0).fill_null(False)
    return shared('gvkey_ee', 'gvkey_or') | shared('gvkey_uo_ee', 'gvkey_uo_or')


# ---- figure style: static PDF, one axis, thin marks, recessive grid ------------------------
# Okabe-Ito colors, which stay distinct under protanopia, deuteranopia and tritanopia. Use them in
# this order: the first four are far apart in every pairing, in gray scale too. Green (5) and
# purple (6) are the closest pair for deuteranopes, so a figure that uses both also varies the
# line style. No figure has a legend: label_ends() names each line where it ends, so color is
# never the only cue.
C = ['#0072B2', '#D55E00', '#000000', '#56B4E9', '#009E73', '#CC79A7']
INK, INK2, GRID = '#191919', '#666666', '#e5e5e5'

plt.rcParams.update({
    'font.family': 'serif',
    'font.serif': ['Times New Roman', 'DejaVu Serif'],
    'mathtext.fontset': 'stix',
    'font.size': 9,
    'axes.edgecolor': INK2,
    'axes.labelcolor': INK,
    'axes.linewidth': 0.6,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.grid': True,
    'axes.grid.axis': 'y',
    'grid.color': GRID,
    'grid.linewidth': 0.6,
    'xtick.color': INK2,
    'ytick.color': INK2,
    'xtick.labelcolor': INK,
    'ytick.labelcolor': INK,
    'lines.linewidth': 1.6,
    'figure.dpi': 150,
    'savefig.bbox': 'tight',
    'pdf.fonttype': 42,
})


def fig(w: float = 6.0, h: float = 2.8):
    return plt.subplots(figsize=(w, h))


def save(f, name: str):
    f.savefig(os.path.join(FIG, name + '.pdf'))
    f.savefig(os.path.join(FIG, name + '.png'), dpi=110)
    plt.close(f)
    print('  figure', name)


def label_ends(ax, labels, size=8, gap=1.5):
    """Name lines at their right ends. Call it last, once the limits and scale are set.

    labels: (line, text) or (line, text, dy) tuples; dy shifts a label by that many points.
    Labels that would overlap are spread apart vertically. A label moved off its line's end gets
    a thin leader in the line's color.
    """
    f = ax.figure
    f.canvas.draw()
    r = f.canvas.get_renderer()
    pt = f.dpi / 72
    items = []
    for lab in labels:
        ln, text, dy = (*lab, 0)[:3]
        ok = [(x, y) for x, y in ln.get_xydata() if y == y]
        px, py = ax.transData.transform(ok[-1])
        t = ax.text(0, 0, text, fontsize=size, color=INK, va='center', linespacing=1.05)
        h = t.get_window_extent(r).height
        items.append(dict(t=t, px=px, py=py, y=py + dy * pt, h=h, c=ln.get_color()))
    items.sort(key=lambda i: i['y'])
    for _ in range(500):            # push overlapping neighbors apart, symmetrically
        moved = False
        for a, b in zip(items, items[1:]):
            need = (a['h'] + b['h']) / 2 + gap * pt - (b['y'] - a['y'])
            if need > 0.05:
                a['y'] -= need / 2
                b['y'] += need / 2
                moved = True
        if not moved:
            break
    inv = ax.transData.inverted()
    for i in items:
        lead = abs(i['y'] - i['py']) > 2.5 * pt
        x = i['px'] + (11 if lead else 4) * pt
        i['t'].set_position(inv.transform((x, i['y'])))
        if lead:
            # data coordinates, because the PDF backend renders at another dpi than the canvas
            ends = inv.transform([(i['px'] + 1 * pt, i['py']), (x - 1.5 * pt, i['y'])])
            ax.plot(*ends.T, color=i['c'], lw=0.7, clip_on=False, scalex=False, scaley=False)


# ---- numbers quoted in the text --------------------------------------------------------------
class Numbers:
    """Collects \\newcommand macros so every number in the prose comes from code."""

    def __init__(self, name: str):
        self.name, self.lines = name, []

    def add(self, key: str, value, fmt: str = '{:,.0f}'):
        s = fmt.format(value) if not isinstance(value, str) else value
        self.lines.append(f'\\newcommand{{\\{key}}}{{{s}}}')
        print(f'  \\{key} = {s}')

    def pct(self, key: str, share: float, digits: int = 1):
        self.add(key, 100 * share, '{:.%df}\\%%' % digits)

    def write(self):
        p = os.path.join(NUM, self.name + '.tex')
        with open(p, 'w', encoding='utf8') as fh:
            fh.write('% generated by paper/code -- do not edit\n' + '\n'.join(self.lines) + '\n')


def utility_grants():
    """PatentsView utility grants: pn (str, no leading zeros), gyear. Cached in data/."""
    import pandas as pd
    import polars as pl
    cache = os.path.join(DATA, '_g_patent_utility.parquet')
    if not os.path.exists(cache):
        g = pd.read_csv(G_PATENT, sep='\t', usecols=['patent_id', 'patent_type', 'patent_date'],
                        dtype=str)
        g = g[g.patent_type == 'utility']
        os.makedirs(DATA, exist_ok=True)
        pl.DataFrame({'pn': g.patent_id.str.lstrip('0').values,
                      'gyear': g.patent_date.str[:4].astype(int).values}).write_parquet(cache)
    return pl.read_parquet(cache)
