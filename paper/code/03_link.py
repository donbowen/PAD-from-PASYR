"""
03_link.py -- the patent-sales sample and its link to Compustat (gvkey link release v2.1).

Reads LINK_DIR/pad_transactions_{gvkey,long}.csv(.zip) and the drop-in documentid table.
Writes figures/fig_link_sample, fig_link_status, tables/tab_link_source.tex,
data/_sale_patents.parquet (used by 04) and numbers/link.tex.
"""

from __future__ import annotations

import os

import pandas as pd
import polars as pl

from common import (C, DATA, FIRST_YEAR, LAST_YEAR, TAB, Numbers, fig, label_ends, link, pad,
                    sales_link, save, within_group)

N = Numbers('link')
plt_years = (FIRST_YEAR, LAST_YEAR)

tx = sales_link()   # one gvkey per firm; lg below is the link as released
tx = tx.with_columns(pl.col('rf_id').cast(pl.Int64),
                     pl.col('record_dt').str.to_date().dt.year().alias('year'))
lg = pl.from_pandas(pd.read_csv(link('pad_transactions_long'), dtype=str)).with_columns(
    pl.col('rf_id').cast(pl.Int64), pl.col('record_dt').str.to_date().dt.year().alias('year'))

N.add('nSales', len(tx))
N.add('nPartySides', len(lg))
N.add('nPartyNames', lg['pad_name'].n_unique())

# ---- patents in each sale (distinct utility grants), from the drop-in documentid ------------
doc = (pl.scan_parquet(pad('documentid'))
       .select('rf_id', 'grant_doc_num', 'grant_date')
       .filter(pl.col('grant_doc_num').str.contains(r'^\d+$'))
       .with_columns(pl.col('grant_doc_num').str.strip_chars_start('0').alias('pn'))
       .join(tx.lazy().select('rf_id', 'record_dt'), on='rf_id')
       .select('rf_id', 'pn', 'grant_date', pl.col('record_dt').str.to_date())
       .unique(['rf_id', 'pn']).collect())
doc.write_parquet(os.path.join(DATA, '_sale_patents.parquet'))
npat = doc.group_by('rf_id').len('npat')
tx = tx.join(npat, on='rf_id', how='left').with_columns(pl.col('npat').fill_null(0))
# Transfers within one corporate group are in the release files but are not sales, so every
# statistic about sales leaves them out. Statistics about the link itself use all recordings.
tx = tx.with_columns(within_group().alias('intra'))
ext = tx.filter(~pl.col('intra'))
extdoc = doc.join(ext.select('rf_id'), on='rf_id')
N.add('nSalePatents', doc['pn'].n_unique())
N.add('nWithin', tx['intra'].sum())
N.pct('shTxIntra', tx['intra'].mean())
N.pct('shPatsWithin', tx.filter('intra')['npat'].sum() / tx['npat'].sum())
N.add('nExtSales', len(ext))
N.add('nExtPatents', extdoc['pn'].n_unique())
N.add('meanPatsPerSale', ext['npat'].mean(), '{:.1f}')
N.pct('shSingleSale', (ext['npat'] == 1).mean())


def by_year(d: pl.DataFrame) -> pd.DataFrame:
    return (d.group_by('year').agg(pl.len().alias('n'), pl.col('npat').sum().alias('pats'))
            .sort('year').to_pandas().set_index('year'))


by, bx = by_year(tx), by_year(ext)
by.join(bx, rsuffix='_ext').to_csv(os.path.join(TAB, 'link_sample_by_year.csv'))
f, axs = fig(7.0, 2.6)
f.clf()
a1, a2 = f.subplots(1, 2)
lines = {}
for a, c, title in [(a1, 'n', 'Recordings (thousands)'),
                    (a2, 'pats', 'Patents in those recordings (thousands)')]:
    solid, = a.plot(by.index, by[c] / 1e3, color=C[0])
    dots, = a.plot(bx.index, bx[c] / 1e3, color=C[1], ls=(0, (1, 1.1)))
    lines[a] = [(solid, 'All'), (dots, 'Without\nwithin-group\ntransfers')]
    a.set_title(title, fontsize=9)
    a.set_xlim(*plt_years)
    a.set_ylim(0, None)
f.tight_layout()
f.subplots_adjust(wspace=0.5)      # room for the left panel's labels
for a, labs in lines.items():
    label_ends(a, labs, size=7.5)
save(f, 'fig_link_sample')
N.add('nSalesNineties', bx.loc[1990:1999, 'n'].mean())
N.add('nSalesTens', bx.loc[2010:2019, 'n'].mean())
N.add('nSalesTwentyFive', bx.loc[2025, 'n'])
N.add('ySalesPeak', str(int(bx.n.idxmax())))
N.add('nSalesPeak', bx.n.max())
# for the comparison with the 2016 paper, which could screen internal transfers only by name
N.add('nSalesToFourteen', by.loc[:2014, 'n'].sum())
N.add('nPairsToFourteen', by.loc[:2014, 'pats'].sum())
N.add('nPatsToFourteen', doc.filter(pl.col('record_dt').dt.year() <= 2014)['pn'].n_unique())

# ---- status of party-sides by year ------------------------------------------------------------
st = (lg.group_by('year', 'status').len().pivot('status', index='year', values='len')
      .fill_null(0).sort('year').to_pandas().set_index('year'))
st = st.div(st.sum(axis=1), axis=0)
f, ax = fig()
ls = [(ax.plot(st.index, 100 * st[s], color=C[i])[0], lab) for i, (s, lab) in enumerate(
    [('LISTED', 'Listed'), ('NOT_LISTED', 'Not listed'), ('UNRESOLVED', 'Unresolved')])]
ax.set_ylabel('Share of party-sides (%)')
ax.set_ylim(0, 60)
ax.set_xlim(*plt_years)
label_ends(ax, ls)
save(f, 'fig_link_status')

tot = lg['status'].value_counts().to_pandas().set_index('status')['count']
for s, k in [('LISTED', 'Listed'), ('NOT_LISTED', 'NotListed'), ('UNRESOLVED', 'Unres')]:
    N.pct(f'shSide{k}', tot[s] / tot.sum())
for side, k in [('ee', 'Buy'), ('or', 'Sell')]:
    s = lg.filter(pl.col('side') == side)
    N.pct(f'shListed{k}', (s['status'] == 'LISTED').mean())

# ---- sales with a listed buyer / seller: all recordings (All), and sales proper ----------------
has = lambda c: pl.col(c).is_not_null() & (pl.col(c) != '')  # noqa: E731
for d, k in [(tx, 'All'), (ext, '')]:
    d = d.with_columns(has('gvkey_ee').alias('lb'), has('gvkey_or').alias('ls'))
    N.pct(f'shTxListedBuyer{k}', d['lb'].mean())
    N.pct(f'shTxListedSeller{k}', d['ls'].mean())
    N.pct(f'shTxBoth{k}', (d['lb'] & d['ls']).mean())

# ---- what is behind the 2014-2017 jump in patents per year (right panel of fig_link_sample) ----
# The two recordings are the largest left in 2015 without within-group transfers: IBM to
# GlobalFoundries, and Hewlett-Packard to Hewlett Packard Enterprise.
IBM_GF, HP_HPE = 365500001, 370790001
for y, k in [(2013, 'Thirteen'), (2014, 'Fourteen'), (2015, 'Fifteen')]:
    N.add(f'nPairs{k}', by.loc[y, 'pats'])
    N.add(f'nExtPairs{k}', bx.loc[y, 'pats'])
msft = pl.col('or_names').str.contains('^MICROSOFT CORP') & pl.col('ee_names').str.contains(
    'MICROSOFT TECHNOLOGY LICENSING')
N.add('nMsftFourteen', tx.filter(msft & (pl.col('year') == 2014))['npat'].sum())
N.add('nIbmGf', tx.filter(pl.col('rf_id') == IBM_GF)['npat'].item())
N.add('nHpHpe', tx.filter(pl.col('rf_id') == HP_HPE)['npat'].item())
assert not tx.filter(pl.col('rf_id').is_in([IBM_GF, HP_HPE]))['intra'].any()

# ---- source table -------------------------------------------------------------------------------
# Precision: share right on the transaction date in a blind, web-checked sample of about 100
# party-sides per source, from the gvkey link's v2.1 validation (scores_v2.md in that repo).
PREC = {('LISTED', 'LLM_CONFIRMED'): '99.0 (101)', ('LISTED', 'LLM'): '91 (103)',
        ('LISTED', 'LLM_OTHER'): '89 (104)', ('LISTED', 'HAIKU_CONFIRMED'): '98 (105)',
        ('NOT_LISTED', 'CLASS_RULE'): '100 (108)', ('NOT_LISTED', 'LLM'): '99 (105)',
        ('NOT_LISTED', 'HAIKU'): '97 (103)', ('NOT_LISTED', 'LLM_OTHER'): '88 (106)'}
DESC = {('LISTED', 'LLM_CONFIRMED'): 'Model picks the firm the DS patent link gives',
        ('LISTED', 'LLM'): 'Model picks another candidate firm',
        ('LISTED', 'LLM_OTHER'): 'Model names a listed owner outside the candidates',
        ('LISTED', 'HAIKU_CONFIRMED'): 'Smaller model confirms the DS link',
        ('NOT_LISTED', 'CLASS_RULE'): 'Person or institution, no accepted link',
        ('NOT_LISTED', 'LLM'): 'Model: no listed owner',
        ('NOT_LISTED', 'HAIKU'): 'Smaller model: no listed owner',
        ('NOT_LISTED', 'LLM_OTHER'): 'Model names an owner not in Compustat',
        ('UNRESOLVED', 'NONE'): 'Never examined (mostly one-transaction names)',
        ('UNRESOLVED', 'model'): 'Model examined it and could not tell',
        ('UNRESOLVED', 'rule'): 'A rule proposed a gvkey that tested below 85\\%'}
src = lg.with_columns(
    pl.when((pl.col('status') == 'UNRESOLVED') & pl.col('source').is_in(['LLM', 'HAIKU']))
    .then(pl.lit('model'))
    .when((pl.col('status') == 'UNRESOLVED') & (pl.col('source') != 'NONE')).then(pl.lit('rule'))
    .otherwise(pl.col('source')).alias('src'))
cnt = src.group_by('status', 'src').len().sort(['status', 'len'], descending=[False, True])
with open(os.path.join(TAB, 'tab_link_source.tex'), 'w') as fh:
    last = None
    for r in cnt.iter_rows(named=True):
        key = (r['status'], r['src'])
        if key not in DESC:
            raise KeyError(key)
        stat = r['status'].replace('_', '\\_') if r['status'] != last else ''
        if r['status'] != last and last is not None:
            fh.write('\\addlinespace\n')
        last = r['status']
        name = r['src'].replace('_', '\\_') if r['src'] not in ('model', 'rule') else \
            {'model': 'LLM, HAIKU', 'rule': 'DS\\_PATENT*, other rules'}[r['src']]
        sh = 100 * r['len'] / len(lg)
        sh = f'{sh:.1f}' if sh >= 0.05 else '$<$0.1'
        fh.write(f'{stat} & \\texttt{{{name}}} & {DESC[key]} & {sh} & '
                 f'{PREC.get(key, "")} \\\\\n')
N.write()
print('done')
