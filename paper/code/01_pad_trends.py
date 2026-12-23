"""
01_pad_trends.py -- descriptive facts about the rebuilt PAD, 1980-2025.

Reads the drop-in tables (PAD_DIR) and, for the publication-lag comparison, the "all" version
(PAD_ALL_DIR). Writes figures/fig_volume*, fig_types, fig_lag, fig_props, fig_foreign,
fig_cohort, tables/tab_summary.tex and numbers/trends.tex.
"""

from __future__ import annotations

import os

import polars as pl

from common import (C, FIRST_YEAR, LAST_YEAR, TAB, Numbers, fig, label_ends, pad, save,
                    utility_grants)

N = Numbers('trends')
Y0, Y1 = FIRST_YEAR, LAST_YEAR
yr = pl.col('record_dt').dt.year().alias('year')
in_window = pl.col('year').is_between(Y0, Y1)

# ---------------------------------------------------------------------------------------------
# Transactions by year: published (drop-in) vs all
# ---------------------------------------------------------------------------------------------
print('volume')
asg = (pl.read_parquet(pad('assignment'), columns=['rf_id', 'record_dt', 'convey_text'])
       .with_columns(yr))
cv = pl.read_parquet(pad('assignment_conveyance'))
asg = asg.join(cv, on='rf_id', how='left')

all_y = (pl.scan_parquet(pad('assignment', 'all')).select(yr).group_by('year').len('n_all')
         .collect())
all_cv = (pl.scan_parquet(pad('assignment', 'all')).select('rf_id', yr)
          .join(pl.scan_parquet(pad('assignment_conveyance', 'all')), on='rf_id')
          .group_by('year').agg(pl.col('employer_assign').sum().alias('emp_all'),
                                pl.len().alias('n_all2'))
          .collect())
vol = (asg.group_by('year').agg(pl.len().alias('n_pub'),
                                pl.col('employer_assign').sum().alias('emp_pub'))
       .join(all_y, on='year', how='full', coalesce=True)
       .join(all_cv, on='year', how='left')
       .filter(in_window).sort('year').fill_null(0))
vol.write_csv(os.path.join(TAB, 'volume_by_year.csv'))

v = vol.to_pandas().set_index('year')
f, ax = fig()
l_all, = ax.plot(v.index, v.n_all / 1e3, color=C[1])
l_pub, = ax.plot(v.index, v.n_pub / 1e3, color=C[0])
ax.set_ylabel('Transactions recorded (thousands)')
ax.set_xlim(Y0, Y1)
ax.set_ylim(0, None)
label_ends(ax, [(l_all, 'All recorded\ntransactions'), (l_pub, 'Drop-in')])
save(f, 'fig_volume')

mon = (pl.scan_parquet(pad('assignment', 'all'))
       .select(pl.col('record_dt').dt.truncate('1mo').alias('m'))
       .filter(pl.col('m') >= pl.date(2019, 1, 1)).group_by('m').len().sort('m').collect()
       .to_pandas().set_index('m')['len'])
mon.to_csv(os.path.join(TAB, 'monthly_all.csv'))
f, ax = fig(6.0, 2.4)
ax.plot(mon.index[:-1], mon.values[:-1] / 1e3, color=C[0], marker='o', ms=2.5)
ax.set_ylabel('Recorded per month (thousands)')
ax.set_ylim(0, None)
save(f, 'fig_monthly')
N.add('nMonFirstHalfTwentyFour', mon.loc['2024-01':'2024-06'].mean())
N.add('nMonLateTwentyFive', mon.loc['2025-10':'2025-12'].mean())
N.add('nMonNineteenTwentyThree', mon.loc['2019-01':'2023-12'].mean())

tot = asg.filter(in_window)
N.add('nTransPub', len(asg))
N.add('nTransWin', len(tot))
N.add('nTransAllWin', v.n_all.sum())
N.add('nTransPubTwentyFive', v.n_pub.loc[2025])
N.add('nTransAllTwentyFive', v.n_all.loc[2025])
N.add('nTransPubTwentyThree', v.n_pub.loc[2023])
N.add('nTransAllTwentyThree', v.n_all.loc[2023])
N.add('nTransPubEightyOne', v.n_pub.loc[1981])
N.add('nYearsUp', str(int((v.n_pub.loc[1981:2023].astype(int).diff() > 0).sum())))
N.pct('shPubTwentyFive', v.n_pub.loc[2025] / v.n_all.loc[2025])
N.pct('shPubTwentyFour', v.n_pub.loc[2024] / v.n_all.loc[2024])
N.pct('shPubTwentyTwo', v.n_pub.loc[2022] / v.n_all.loc[2022])
N.pct('shEmpPub', tot['employer_assign'].mean())
N.pct('shEmpPubEighties', asg.filter(pl.col('year').is_between(1981, 1989))['employer_assign'].mean())
N.pct('shEmpPubLate', asg.filter(pl.col('year').is_between(2015, 2023))['employer_assign'].mean())

# ---------------------------------------------------------------------------------------------
# Non-employer transactions by type
# ---------------------------------------------------------------------------------------------
print('types')
lic = pl.col('convey_text').str.contains('LICENS') & (pl.col('convey_ty') != 'govern')
typ = (pl.when(pl.col('employer_assign') == 1).then(pl.lit('employer'))
       .when(lic).then(pl.lit('license'))
       .when(pl.col('convey_ty').is_in(['assignment', 'missing', 'other', 'employee']))
       .then(pl.lit('assignment'))
       .when(pl.col('convey_ty').is_in(['merger', 'namechg'])).then(pl.lit('merger/name'))
       .otherwise(pl.col('convey_ty')).alias('kind'))
asg = asg.with_columns(typ)
kinds = (asg.filter(in_window).group_by('year', 'kind').len()
         .pivot('kind', index='year', values='len', sort_columns=True).sort('year').fill_null(0)
         .to_pandas()
         .set_index('year'))
kinds.to_csv(os.path.join(TAB, 'types_by_year.csv'))
small = [('merger/name', 'Merger or\nname change', C[0], '-'), ('correct', 'Correction', C[1], '-'),
         ('security', 'Security interest', C[2], '-'),
         ('govern', 'Government interest', C[4], (0, (4, 1.5))),
         ('release', 'Release of security', C[5], (0, (1.2, 1.2))), ('license', 'License', C[3], '-')]
f, ax = fig(6.6, 2.9)
f.clf()
a1, a2 = f.subplots(1, 2)
ls1 = [(a1.plot(kinds.index, kinds['assignment'] / 1e3, color=C[0])[0], 'Assignment'),
       (a1.plot(kinds.index, kinds[[k for k, *_ in small]].sum(axis=1) / 1e3, color=C[1])[0],
        'All other\ntypes')]
ls2 = [(a2.plot(kinds.index, kinds[k] / 1e3, color=c, ls=s, lw=1.4)[0], lab)
       for k, lab, c, s in small]
a1.set_title('Transactions recorded (thousands)', fontsize=9)
a2.set_title('Other types, enlarged (thousands)', fontsize=9)
for a in (a1, a2):
    a.set_ylim(0, None)
    a.set_xlim(Y0, Y1)
f.tight_layout()
f.subplots_adjust(wspace=0.55)
label_ends(a1, ls1)
label_ends(a2, ls2)
save(f, 'fig_types')

k = kinds.loc[Y0:Y1]
N.add('nNonEmp', (k.drop(columns='employer')).values.sum())
for key, col in [('Asg', 'assignment'), ('Sec', 'security'), ('Rel', 'release'),
                 ('Lic', 'license'), ('Gov', 'govern'), ('Mrg', 'merger/name'), ('Cor', 'correct')]:
    N.add(f'nType{key}', k[col].sum())
N.add('nSecEighties', k.loc[1981:1985, 'security'].mean())
N.add('nSecTen', k.loc[2010, 'security'])
N.add('nSecLate', k.loc[2015:2025, 'security'].mean())
N.add('nAsgNinetyFive', k.loc[1995, 'assignment'])
N.add('nAsgPeak', k['assignment'].max())
N.add('yAsgPeak', str(int(k['assignment'].idxmax())))

# ---------------------------------------------------------------------------------------------
# Lag from execution to recording
# ---------------------------------------------------------------------------------------------
print('lag')
ex = (pl.scan_parquet(pad('assignor')).group_by('rf_id').agg(pl.col('exec_dt').max().alias('ex'))
      .collect())
lag = (asg.select('rf_id', 'record_dt', 'year', 'employer_assign').join(ex, on='rf_id')
       .with_columns(((pl.col('record_dt') - pl.col('ex')).dt.total_days()).alias('lag'))
       .filter(pl.col('lag').is_between(0, 365 * 50), in_window))
lg = (lag.group_by('year', 'employer_assign')
      .agg(pl.col('lag').median().alias('p50'), pl.col('lag').quantile(0.9).alias('p90'))
      .sort('year').to_pandas())
f, ax = fig()
ls = []
for e, lab, c in [(1, 'Employer', C[0]), (0, 'All other', C[1])]:
    s = lg[lg.employer_assign == e].set_index('year')
    ls += [(ax.plot(s.index, s.p50, color=c)[0], f'{lab}, median'),
           (ax.plot(s.index, s.p90, color=c, ls='--', lw=1.1)[0], f'{lab}, 90th pct.')]
ax.set_yscale('log')
ax.set_yticks([3, 10, 30, 100, 300, 1000])
ax.set_yticklabels(['3', '10', '30', '100', '300', '1,000'])
ax.set_ylabel('Days from execution to recording')
ax.set_xlim(Y0, Y1)
label_ends(ax, ls)
save(f, 'fig_lag')
l2 = lg.set_index(['employer_assign', 'year'])['p50']
N.add('lagEmpEighties', l2.loc[1].loc[1981:1989].mean())
N.add('lagEmpLate', l2.loc[1].loc[2015:2025].mean())
N.add('lagOthEighties', l2.loc[0].loc[1981:1989].mean())
N.add('lagOthLate', l2.loc[0].loc[2015:2025].mean())
N.add('lagEmpTwentyFour', l2.loc[1].loc[2024])
N.add('lagEmpTwentyFive', l2.loc[1].loc[2025])
p90_min = lg[lg.employer_assign == 0].set_index('year').p90.loc[2010:2025].min() // 365
N.add('lagOthNinetyMin', {3: 'three', 4: 'four', 5: 'five'}[int(p90_min)])
N.pct('shOthWithinYear', lag.filter(pl.col('employer_assign') == 0)
      .select((pl.col('lag') <= 365).mean()).item())

# ---------------------------------------------------------------------------------------------
# Properties per transaction
# ---------------------------------------------------------------------------------------------
print('properties')
doc = pl.read_parquet(pad('documentid'),
                      columns=['rf_id', 'appno_doc_num', 'grant_doc_num', 'grant_date'])
per = doc.group_by('rf_id').len('np')
pp = (asg.select('rf_id', 'year', 'employer_assign').join(per, on='rf_id').filter(in_window))
pps = (pp.filter(pl.col('employer_assign') == 0).group_by('year')
       .agg(pl.col('np').mean().alias('mean'), (pl.col('np') == 1).mean().alias('single'),
            pl.col('np').quantile(0.99).alias('p99'), pl.col('np').sum().alias('props'))
       .sort('year').to_pandas().set_index('year'))
f, ax = fig(6.4, 2.5)
f.clf()
a1, a2 = f.subplots(1, 2)
a1.plot(pps.index, 100 * pps.single, color=C[0])
a1.set_title('Share with one property (%)', fontsize=9)
a1.set_ylim(0, 100)
a2.plot(pps.index, pps['mean'], color=C[0])
a2.set_title('Mean properties per transaction', fontsize=9)
a2.set_ylim(0, None)
for a in (a1, a2):
    a.set_xlim(Y0, Y1)
f.tight_layout()
save(f, 'fig_props')
N.add('meanPropsNonEmp', pp.filter(pl.col('employer_assign') == 0)['np'].mean(), '{:.1f}')
N.pct('shSingleNonEmp', pp.filter(pl.col('employer_assign') == 0)
      .select((pl.col('np') == 1).mean()).item())
N.pct('shSingleEmp', pp.filter(pl.col('employer_assign') == 1)
      .select((pl.col('np') == 1).mean()).item())
N.add('maxProps', pp['np'].max())

# ---------------------------------------------------------------------------------------------
# Foreign assignees
# ---------------------------------------------------------------------------------------------
print('foreign')
ee = (pl.read_parquet(pad('assignee'), columns=['rf_id', 'ee_country'])
      .with_columns((pl.col('ee_country').is_not_null()
                     & (pl.col('ee_country') != 'UNITED STATES')).alias('foreign'))
      .group_by('rf_id').agg(pl.col('foreign').any())
      .join(asg.select('rf_id', 'year', 'employer_assign'), on='rf_id').filter(in_window))
fr = (ee.group_by('year', 'employer_assign').agg(pl.col('foreign').mean()).sort('year')
      .to_pandas())
f, ax = fig()
ls = []
for e, lab, c in [(1, 'Employer\nassignments', C[0]), (0, 'All other\ntransactions', C[1])]:
    s = fr[fr.employer_assign == e].set_index('year')
    ls.append((ax.plot(s.index, 100 * s.foreign, color=c)[0], lab))
ax.set_ylabel('Share with a foreign assignee (%)')
ax.set_ylim(0, None)
ax.set_xlim(Y0, Y1)
label_ends(ax, ls)
save(f, 'fig_foreign')
fr2 = fr.set_index(['employer_assign', 'year'])['foreign']
N.pct('shForEmpEighties', fr2.loc[1].loc[1981:1985].mean())
N.pct('shForEmpLate', fr2.loc[1].loc[2021:2025].mean())
N.pct('shForOthLate', fr2.loc[0].loc[2021:2025].mean())

# ---------------------------------------------------------------------------------------------
# Granted utility patents by grant year: share ever in each kind of transaction
# ---------------------------------------------------------------------------------------------
print('cohort')
grants = utility_grants()
pk = (doc.filter(pl.col('grant_doc_num').str.contains(r'^\d+$'))
      .select(pl.col('grant_doc_num').str.strip_chars_start('0').alias('pn'), 'rf_id')
      .join(asg.select('rf_id', 'kind'), on='rf_id')
      .group_by('pn').agg([(pl.col('kind') == k).any().alias(k)
                           for k in ['employer', 'assignment', 'security', 'license']]
                          + [pl.lit(True).alias('any')]))
coh = (grants.join(pk, on='pn', how='left').fill_null(False)
       .group_by('gyear').agg([pl.col(c).mean() for c in
                               ['any', 'employer', 'assignment', 'security', 'license']]
                              + [pl.len().alias('n')])
       .filter(pl.col('gyear').is_between(Y0, Y1)).sort('gyear').to_pandas().set_index('gyear'))
coh.to_csv(os.path.join(TAB, 'cohort_shares.csv'))
f, ax = fig()
ls = [(ax.plot(coh.index, 100 * coh[c], color=C[i])[0], *lab) for i, (c, *lab) in enumerate(
    [('any', 'Any transaction'), ('assignment', 'Non-employer\nassignment'),
     ('security', 'Security interest'), ('license', 'License', 5)])]
ax.set_ylabel('Share of utility patents granted (%)')
ax.set_xlabel('Grant year')
ax.set_ylim(0, 100)
ax.set_xlim(Y0, Y1)
label_ends(ax, ls)
save(f, 'fig_cohort')
N.pct('shAnyEighties', coh.loc[1980:1984, 'any'].mean())
N.pct('shAnyLate', coh.loc[2015:2019, 'any'].mean())
N.pct('shAsgEighties', coh.loc[1980:1984, 'assignment'].mean())
N.pct('shAsgLate', coh.loc[2010:2014, 'assignment'].mean())
N.pct('shSecEighties', coh.loc[1980:1984, 'security'].mean())
N.pct('shSecLate', coh.loc[2010:2014, 'security'].mean())
N.add('nGrants', coh['n'].sum())

# ---------------------------------------------------------------------------------------------
# Table: the drop-in tables by recording period
# ---------------------------------------------------------------------------------------------
print('summary table')
ids = asg.select('rf_id', 'year')
nor = pl.read_parquet(pad('assignor'), columns=['rf_id']).group_by('rf_id').len('n_or')
nee = pl.read_parquet(pad('assignee'), columns=['rf_id']).group_by('rf_id').len('n_ee')
d2 = doc.with_columns(pl.col('grant_doc_num').str.contains(r'^\d+$').fill_null(False).alias('util'))
bins = [(1980, 1989), (1990, 1999), (2000, 2009), (2010, 2019), (2020, 2025), (1980, 2025)]
rows = []
for a, b in bins:
    r = ids.filter(pl.col('year').is_between(a, b))
    t = r.join(cv, on='rf_id')
    dd = d2.join(r, on='rf_id')
    rows.append([f'{a}--{b}' if (a, b) != (1980, 2025) else r'\textbf{1980--2025}',
                 len(r), t['employer_assign'].mean(),
                 r.join(nor, on='rf_id')['n_or'].sum(), r.join(nee, on='rf_id')['n_ee'].sum(),
                 len(dd), dd['appno_doc_num'].n_unique(),
                 dd.filter('util')['grant_doc_num'].n_unique()])
with open(os.path.join(TAB, 'tab_summary.tex'), 'w') as fh:
    for i, r in enumerate(rows):
        if i == len(rows) - 1:
            fh.write('\\midrule\n')
        fh.write(f'{r[0]} & {r[1]/1e6:,.2f} & {100*r[2]:.1f} & {r[3]/1e6:,.2f} & '
                 f'{r[4]/1e6:,.2f} & {r[5]/1e6:,.2f} & {r[6]/1e6:,.2f} & {r[7]/1e6:,.2f} \\\\\n')
N.add('nPropsWin', rows[-1][5])
N.add('nAppsWin', rows[-1][6])
N.add('nPatsWin', rows[-1][7])
N.write()
print('done')
