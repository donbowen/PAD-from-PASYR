"""
04_public_firms.py -- public-firm participation in the patent market, 1980-2025.

Follows Figure 1 and Table 1 of Bowen's job market paper ("Patent acquisitions, investment,
and contracting"), which used PAD through 2014 and a fuzzy name match.

Sample: Compustat North America firm-years (data/compustat_funda.dta from
code/00_get_compustat.do), fyear 1980-2025, total assets > 0, excluding utilities (SIC 49),
financials (SIC 60-69) and public administration / non-classifiable (SIC 90-99).

A firm buys (sells) in a year if a sale recorded in that calendar year names it, or a
subsidiary it owns, as a LISTED assignee (assignor) in the gvkey link. Transfers within one
corporate group (common.within_group) are not sales and are dropped from everything here.

Writes figures/fig_firm_*, tables/tab_firms.tex and numbers/firms.tex.
"""

from __future__ import annotations

import os

import pandas as pd
import polars as pl

from common import (C, COMPUSTAT, DATA, FIRST_YEAR, KPSS, LAST_YEAR, TAB, Numbers, fig, label_ends,
                    link, save, utility_grants, within_group)

N = Numbers('firms')
Y0, Y1 = FIRST_YEAR, LAST_YEAR

# ---- Compustat sample ------------------------------------------------------------------------
cs = pd.read_stata(COMPUSTAT)
cs = cs[(cs.fyear.between(Y0, Y1)) & (cs['at'] > 0)]
sic2 = cs.sich // 100
cs = cs[~(sic2.eq(49) | sic2.between(60, 69) | sic2.between(90, 99))]
cs = pl.from_pandas(cs[['gvkey', 'fyear', 'lpermno', 'at', 'sale', 'xrd', 'oibdp']]).rename(
    {'fyear': 'year'}).with_columns(pl.col('year').cast(pl.Int32))
N.add('nFirmYears', len(cs))
N.add('nFirms', cs['gvkey'].n_unique())

# ---- firm-year activity from the gvkey link ----------------------------------------------------
tx = pl.from_pandas(pd.read_csv(link('pad_transactions_gvkey'), dtype=str)).with_columns(
    pl.col('rf_id').cast(pl.Int64), pl.col('record_dt').str.to_date().dt.year()
    .cast(pl.Int32).alias('year'))
pats = pl.read_parquet(os.path.join(DATA, '_sale_patents.parquet'))   # from 03_link.py
npat = pats.group_by('rf_id').len('npat')
tx = (tx.join(npat, on='rf_id', how='left').with_columns(pl.col('npat').fill_null(0))
      .filter(~within_group()))
pats = pats.join(tx.select('rf_id'), on='rf_id')


def side(s: str) -> pl.DataFrame:
    """gvkey-year rows for one side of the sales."""
    return (tx.select('rf_id', 'year', 'npat', pl.col(f'gvkey_{s}').str.split('|').alias('g'))
            .filter(pl.col('g').is_not_null())
            .explode('g').rename({'g': 'gvkey'})
            .group_by('gvkey', 'year').agg(pl.len().alias(f'n_{s}'),
                                           pl.col('npat').sum().alias(f'pats_{s}')))


act = side('ee').join(side('or'), on=['gvkey', 'year'], how='full', coalesce=True)
p = (cs.join(act, on=['gvkey', 'year'], how='left').fill_null(0)
     .with_columns((pl.col('n_ee') > 0).alias('buy'), (pl.col('n_or') > 0).alias('sell'))
     .with_columns((pl.col('buy') | pl.col('sell')).alias('either')))
# share of LISTED buy-side activity that lands in the Compustat sample (rest: excluded SICs etc.)
N.pct('shActInSample', p['n_ee'].sum() / act['n_ee'].fill_null(0).sum())

# ---- patent grants by firm-year (KPSS, permno -> gvkey via the CCM link) ----------------------
k = pd.read_stata(KPSS, columns=['permno', 'issue_date'])
k = pl.from_pandas(k).with_columns(pl.col('issue_date').dt.year().cast(pl.Int32).alias('year'),
                                   pl.col('permno').cast(pl.Float64).alias('lpermno'))
kg = k.group_by('lpermno', 'year').len('grants')
p = p.join(kg, on=['lpermno', 'year'], how='left').with_columns(pl.col('grants').fill_null(0))
KPSS_LAST = int(k['year'].max())
N.add('kpssLast', str(KPSS_LAST))

# ---- Figure: fraction of firms in the market -------------------------------------------------
fy = (p.group_by('year').agg(pl.col('buy').mean(), pl.col('sell').mean(), pl.col('either').mean(),
                             pl.col('either').filter(pl.col('xrd') > 0).mean().alias('either_rd'),
                             pl.len().alias('n'))
      .sort('year').to_pandas().set_index('year'))
fy.to_csv(os.path.join(TAB, 'firm_participation_by_year.csv'))
f, ax = fig()
ls = [(ax.plot(fy.index, 100 * fy[c], color=C[i])[0], lab) for i, (c, lab) in enumerate(
    [('either_rd', 'Buy or sell, R&D firms'), ('either', 'Buy or sell, all firms'),
     ('buy', 'Buy, all firms'), ('sell', 'Sell, all firms')])]
ax.set_ylabel('Share of Compustat firms (%)')
ax.set_ylim(0, None)
ax.set_xlim(Y0, Y1)
label_ends(ax, ls)
save(f, 'fig_firm_participation')
for key, a, b in [('Early', 1980, 1984), ('JMP', 2006, 2010), ('Peak', 2010, 2014),
                  ('Late', 2019, 2023)]:
    N.pct(f'shEither{key}', fy.loc[a:b, 'either'].mean())
    N.pct(f'shEitherRD{key}', fy.loc[a:b, 'either_rd'].mean())
    N.pct(f'shBuy{key}', fy.loc[a:b, 'buy'].mean())
N.pct('shEitherTwentyFive', fy.loc[2025, 'either'])
N.add('yEitherMax', str(int(fy.either.idxmax())))
N.pct('shEitherMax', fy.either.max())

# ---- Figure: volume of patents bought by public firms ---------------------------------------
vol = (p.group_by('year').agg(pl.col('pats_ee').sum()).sort('year').to_pandas().set_index('year'))
allv = (tx.group_by('year').agg(pl.col('npat').sum()).sort('year').to_pandas().set_index('year'))
f, ax = fig()
l_all, = ax.plot(allv.index, allv.npat / 1e3, color=C[1])
l_pub, = ax.plot(vol.index, vol.pats_ee / 1e3, color=C[0])
ax.set_ylabel('Patents in sales (thousands)')
ax.set_ylim(0, None)
ax.set_xlim(Y0, Y1)
label_ends(ax, [(l_all, 'All buyers'), (l_pub, 'Compustat buyers')])
save(f, 'fig_firm_volume')
N.add('nPatsBoughtEarly', vol.loc[1981:1984, 'pats_ee'].mean())
N.add('nPatsBoughtLate', vol.loc[2015:2019, 'pats_ee'].mean())
N.pct('shPatsPublicEarly', vol.loc[1981:1989, 'pats_ee'].sum() / allv.loc[1981:1989, 'npat'].sum())
N.pct('shPatsPublicLate', vol.loc[2015:2025, 'pats_ee'].sum() / allv.loc[2015:2025, 'npat'].sum())

# ---- Figure: share of each grant cohort sold, by 2025 and within four years ---------------
g = utility_grants()
first = pats.group_by('pn').agg(pl.col('record_dt').min().dt.year().alias('sy'))
coh = (g.join(first, on='pn', how='left')
       .group_by('gyear').agg(pl.col('sy').is_not_null().mean().alias('ever'),
                              (pl.col('sy') <= pl.col('gyear') + 4).fill_null(False).mean()
                              .alias('four'))
       .filter(pl.col('gyear').is_between(Y0, Y1)).sort('gyear').to_pandas().set_index('gyear'))
coh.to_csv(os.path.join(TAB, 'cohort_sold.csv'))
f, ax = fig()
l_ever, = ax.plot(coh.index, 100 * coh.ever, color=C[0])
four = coh.loc[:Y1 - 4]
l_four, = ax.plot(four.index, 100 * four.four, color=C[1], ls='--')
ax.set_ylabel('Share of utility patents (%)')
ax.set_xlabel('Grant year')
ax.set_ylim(0, None)
ax.set_xlim(Y0, Y1)
label_ends(ax, [(l_ever, f'Sold by the\nend of {Y1}'), (l_four, 'Sold within\nfour years', 16)])
save(f, 'fig_firm_cohort')
N.pct('shSoldEverEighties', coh.loc[1980:1984, 'ever'].mean())
N.pct('shSoldEverNineties', coh.loc[1995:1999, 'ever'].mean())
N.pct('shSoldFourEighties', coh.loc[1980:1984, 'four'].mean())
N.pct('shSoldFourLate', coh.loc[2015:2021, 'four'].mean())
N.add('yFourMax', str(int(coh.loc[:Y1 - 4, 'four'].idxmax())))
N.pct('shSoldFourMax', coh.loc[:Y1 - 4, 'four'].max())

# ---- Table: fraction of Compustat values in transaction years --------------------------------
def shares(d: pl.DataFrame, flag: str) -> dict:
    """Average over years of the share of each total accounted for by firm-years with flag."""
    vals = {'Firm-years': pl.lit(1.0), 'Assets': pl.col('at'), 'Sales': pl.col('sale'),
            'Profits (OIBDP)': pl.col('oibdp').clip(lower_bound=0),
            'R\\&D expenses': pl.col('xrd'), 'Patent grants': pl.col('grants')}
    out = {}
    for name, e in vals.items():
        dd = d if name != 'Patent grants' else d.filter(pl.col('year') <= KPSS_LAST)
        s = (dd.with_columns(e.fill_null(0).alias('v'))
             .group_by('year').agg((pl.col('v').filter(pl.col(flag)).sum() / pl.col('v').sum())
                                   .alias('s')))
        out[name] = s['s'].mean()
    return out


periods = [('1980--2010', 1980, 2010), ('2011--2025', 2011, 2025), ('1980--2025', 1980, 2025)]
cols = []
for lab, a, b in periods:
    d = p.filter(pl.col('year').is_between(a, b))
    life = d.group_by('gvkey').agg(pl.col('buy').any(), pl.col('sell').any(), pl.col('either').any())
    for flag in ('buy', 'sell', 'either'):
        r = {'Firms (ever)': life[flag].mean()}
        r.update(shares(d, flag))
        cols.append(r)
rows = list(cols[0].keys())
with open(os.path.join(TAB, 'tab_firms.tex'), 'w') as fh:
    for i, r in enumerate(rows):
        if i == 1:
            fh.write('\\addlinespace\n\\multicolumn{10}{l}{\\textit{Share of annual totals in '
                     'firm-years that buy, sell, or either (average over years)}} \\\\\n')
        fh.write(r + ' & ' + ' & '.join(f'{100 * c[r]:.1f}' for c in cols) + ' \\\\\n')
jmp = cols[0:3]
for i, k_ in enumerate(['Buy', 'Sell', 'Either']):
    N.pct(f'lifeJMP{k_}', jmp[i]['Firms (ever)'])
    N.pct(f'fyJMP{k_}', jmp[i]['Firm-years'])
    N.pct(f'rdJMP{k_}', jmp[i]['R\\&D expenses'])
    N.pct(f'grantsJMP{k_}', jmp[i]['Patent grants'])
full = cols[6:9]
for i, k_ in enumerate(['Buy', 'Sell', 'Either']):
    N.pct(f'lifeAll{k_}', full[i]['Firms (ever)'])
    N.pct(f'fyAll{k_}', full[i]['Firm-years'])
    N.pct(f'rdAll{k_}', full[i]['R\\&D expenses'])
    N.pct(f'grantsAll{k_}', full[i]['Patent grants'])
    N.pct(f'atAll{k_}', full[i]['Assets'])
N.write()
print('done')
