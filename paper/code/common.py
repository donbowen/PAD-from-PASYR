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


# ---- one gvkey per firm -----------------------------------------------------------------------
# The link sometimes gives one company two gvkeys, which makes its internal transfers look like
# sales and splits its trades. sales_link() corrects this; the release files are not changed.
#
# Second Compustat records (pro forma, pre-FASB 94, or discontinued) with no financials of their own
# in the years they are used, and the company's main record.
MAIN_RECORD = {
    '020357': '005047',  # General Electric (see also the British GEC below)
    '020355': '005073',  # General Motors
    '002405': '001932',  # British American Tobacco
    '186555': '064480',  # Rovi / TiVo Corp
    '023361': '027845',  # Actavis / Allergan plc
    '024189': '010443',  # Tenneco
    '179892': '063892',  # National Oilwell Varco
    '163116': '063892',  # National Oilwell Varco
    '024144': '005492',  # Harris / L3Harris
    '020952': '001246',  # Alco Standard / IKON
    '179120': '012886',  # News Corp (the pre-2013 company) / Twenty-First Century Fox
    '162370': '015803',  # QLT / Novelion
    '020363': '001408',  # American Brands / Fortune Brands / Beam
    '164273': '015855',  # Symantec / Gen Digital
    '187337': '029830',  # Rock-Tenn / WestRock
    '162727': '003504',  # Cooper Companies
    '024632': '015172',  # Fiat
    '165682': '012540',  # Adobe
    '020578': '004641',  # Figgie International / Scott Technologies
    '020367': '005342',  # Dial Corp (AZ) / Viad / MoneyGram
    '176984': '007241',  # CVS
    '145439': '011781',  # PanCanadian / Encana / Ovintiv
    '017458': '006682',  # Leucadia / Jefferies
    '179126': '028853',  # Arris
}
# 148709 (Hewlett-Packard, pro forma) is left alone: its only party is HP Intellectual Corp., a
# Black & Decker household-products unit, not Hewlett-Packard.

# Pairs of gvkeys that both have financials but are one company, or a parent and a majority-owned
# subsidiary with its own listing. Used only to flag transfers within a group.
SAME_GROUP = [
    ('101410', '210418'),  # ABB
    ('012233', '119053'),  # Genzyme
    ('062671', '002271'),  # Blount
    ('010846', '010845'),  # Unilever
    ('019565', '017535'),  # Rio Tinto
    ('010006', '008618'),  # Pittway
    ('124556', '151016'),  # Dade Behring
    ('021438', '160681'),  # Hyster-Yale
    ('003620', '003619'),  # Crown Cork & Seal / Crown Holdings
    ('175689', '001762'),  # Armstrong World Industries / Armstrong Holdings
    ('013934', '100049'),  # Hoechst Celanese / Hoechst
    ('326765', '019349'),  # Siemens Healthineers / Siemens
    ('100516', '018729'),  # Kyowa Kirin / Kirin
]


def british_gec(long):
    """Parties the link gives GE's 020357 that belong to Britain's General Electric Company plc
    (GEC, later Marconi), which is not in Compustat."""
    return long.gvkey.eq('020357') & ((long.record_dt < '2000-01-01')
                                      | long.pad_name.fillna('').str.startswith('MARCONI'))


def one_gvkey(long):
    """pad_transactions_long (pandas, all text) with one gvkey per firm."""
    d, name, gec = long.copy(), long.pad_name.fillna(''), british_gec(long)
    d.loc[gec, 'status'] = 'NOT_LISTED'
    d.loc[gec, ['gvkey', 'gvkey_uo']] = None
    # 004060 is Dow Chemical until the 2017 merger. E. I. du Pont and its units belong to 004087.
    dupont = (name.str.contains(r'DU ?PONT|PIONEER HI|DANISCO') & ~name.str.contains(r'\bDOW\b')
              & (d.record_dt < '2017-09-01'))
    for c in ('gvkey', 'gvkey_uo'):
        d.loc[dupont & d[c].eq('004060'), c] = '004087'
        d[c] = d[c].replace(MAIN_RECORD)
    return d


def sales_link(correct: bool = True):
    """pad_transactions_gvkey (polars) with its gvkeys rebuilt from the party-level file."""
    import pandas as pd
    import polars as pl
    tx = pd.read_csv(link('pad_transactions_gvkey'), dtype=str)
    lg = pd.read_csv(link('pad_transactions_long'), dtype=str)
    gec = lg[british_gec(lg)]
    tx['gec'] = (tx.rf_id.isin(gec.rf_id[gec.side == 'ee'])
                 & tx.rf_id.isin(gec.rf_id[gec.side == 'or']))
    if correct:
        lg = one_gvkey(lg)
    for c in ('gvkey', 'gvkey_uo'):
        d = lg.loc[lg.status.eq('LISTED') & lg[c].notna(), ['rf_id', 'side', c]].drop_duplicates()
        s = d.sort_values(c).groupby(['rf_id', 'side'])[c].agg('|'.join).unstack()
        for side in ('ee', 'or'):
            tx[f'{c}_{side}'] = tx.rf_id.map(s[side])
    return pl.from_pandas(tx)


def within_group():
    """Polars flag for sales_link(): a transfer inside one corporate group, not a sale.

    True if some buyer and some seller share a gvkey or an ultimate-owner gvkey on the recording
    date, are a SAME_GROUP pair, or are both British GEC. Otherwise both sides must be LISTED, so
    transfers inside private groups are not caught. The release files keep these rows; 03 and 04 drop them.
    """
    import polars as pl
    parent = dict(SAME_GROUP)

    def shared(a: str, b: str):
        ids = [pl.col(c).str.split('|').list.eval(pl.element().replace(parent)) for c in (a, b)]
        return (ids[0].list.set_intersection(ids[1]).list.len() > 0).fill_null(False)
    return (shared('gvkey_ee', 'gvkey_or') | shared('gvkey_uo_ee', 'gvkey_uo_or')
            | pl.col('gec'))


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
