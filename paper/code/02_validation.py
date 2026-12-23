"""
02_validation.py -- how the drop-in compares with the 2023 PAD release.

Reads only outputs/validation/*.csv, which code/06_validate.py writes and git tracks, so it runs
without any data. Writes figures/fig_coverage, tables/tab_agree.tex, tables/tab_docrows.tex and
numbers/validation.tex.
"""

from __future__ import annotations

import os

import pandas as pd

from common import C, TAB, VALIDATION, Numbers, fig, label_ends, save

N = Numbers('validation')
v = lambda name: pd.read_csv(os.path.join(VALIDATION, name + '.csv'))  # noqa: E731

# ---- coverage by recording year: the two vintages ------------------------------------------
cov = v('coverage_by_year').set_index('record_year').loc[1980:2025]
cov['v2023'] = cov.both + cov.only_2023
cov['v2026'] = cov.both + cov.only_new
f, ax = fig()
l26, = ax.plot(cov.index, cov.v2026 / 1e3, color=C[0])
old = cov.loc[:2024]            # the 2023 release ends in early 2024
l23, = ax.plot(old.index, old.v2023 / 1e3, color=C[1], ls='--')
lon, = ax.plot(old.index, old.only_2023 / 1e3, color=C[2], lw=1.1)
ax.set_ylabel('Transactions (thousands)')
ax.set_xlim(1980, 2025)
ax.set_ylim(0, None)
label_ends(ax, [(l26, 'This release'), (l23, '2023 release', 22), (lon, 'In 2023 release only', 9)])
save(f, 'fig_coverage')

a = v('assignment').set_index('column')
n_both = int(a.loc[a.index[0], 'n'])
N.add('nBoth', n_both)
N.add('nOnlyNew', a.loc[a.index[0], 'filled'])
N.add('nOnlyOld', a.loc[a.index[0], 'emptied'])
N.pct('shOnlyOld', a.loc[a.index[0], 'emptied'] / (n_both + a.loc[a.index[0], 'emptied']))
N.add('nOldTwentyTwo', cov.loc[2022, 'v2023'])
N.add('nNewTwentyTwo', cov.loc[2022, 'v2026'])
N.add('nOldTwentyThree', cov.loc[2023, 'v2023'])
N.add('nNewTwentyThree', cov.loc[2023, 'v2026'])
N.pct('shOnlyNewPreTwentyTwo', cov.loc[:2021, 'only_new'].sum() / cov.loc[:2021, 'v2026'].sum(), 2)

# ---- column agreement on shared transactions -------------------------------------------------
def share(table, col):
    t = v(table).set_index('column')
    return t.loc[col, 'share_equal']


rows = [
    ('assignment', 'reel\\_no, frame\\_no, record\\_dt, page\\_count',
     min(share('assignment', c) for c in ['reel_no', 'frame_no', 'record_dt', 'page_count']), ''),
    ('assignment', 'cname, caddress\\_1--4',
     min(share('assignment', c) for c in ['cname', 'caddress_1', 'caddress_2', 'caddress_3',
                                           'caddress_4']), 'one record each'),
    ('assignment', 'convey\\_text', share('assignment', 'convey_text'), 'reworded by the USPTO'),
    ('assignor', 'rows, or\\_name, exec\\_dt',
     min(share('assignor', c) for c in ['(row count)', 'or_name', 'exec_dt']),
     'assignors added or removed'),
    ('assignee', 'rows per transaction', share('assignee', '(row count)'), ''),
    ('assignee', 'ee\\_name, addresses, city, postcode',
     min(share('assignee', c) for c in ['ee_name', 'ee_address_1', 'ee_address_2', 'ee_city',
                                         'ee_postcode']), ''),
    ('assignee', 'ee\\_state, ee\\_country',
     min(share('assignee', c) for c in ['ee_state', 'ee_country']), 'places recoded'),
    ('assignment\\_conveyance', 'convey\\_ty', share('assignment_conveyance', 'convey_ty'),
     '2 transactions'),
    ('assignment\\_conveyance', 'employer\\_assign',
     share('assignment_conveyance', 'employer_assign'), 'inputs changed'),
    ('documentid', 'properties per transaction', share('documentid', '(row count)'),
     'pre-1981 and PCT properties'),
]


def fmt(x):
    if x == 1:
        return '100'
    for d in (2, 3, 4, 5):
        s = f'{100 * x:.{d}f}'
        if not s.startswith('100'):
            return s
    return f'{100 * x:.6f}'


with open(os.path.join(TAB, 'tab_agree.tex'), 'w') as fh:
    for t, c, s, note in rows:
        fh.write(f'\\texttt{{{t}}} & \\texttt{{{c}}} & {fmt(s)} & {note} \\\\\n')

N.pct('agreeConvTy', share('assignment_conveyance', 'convey_ty'), 5)
N.pct('agreeEmp', share('assignment_conveyance', 'employer_assign'), 2)
N.add('nEmpDiffer', v('assignment_conveyance').set_index('column').loc['employer_assign', 'changed'])

# ---- documentid and documentid_admin, property by property ------------------------------------
d = v('documentid_rows').set_index('column')
nd = int(d.iloc[0]['n'])
N.add('nDocRows', nd)
with open(os.path.join(TAB, 'tab_docrows.tex'), 'w') as fh:
    for c in ['grant_doc_num', 'grant_date', 'pgpub_doc_num', 'appno_date', 'title']:
        r = d.loc[c]
        fh.write(f'\\texttt{{{c.replace("_", chr(92) + "_")}}} & {fmt(r.share_equal)} & '
                 f'{int(r.filled):,} & {int(r.emptied):,} & {int(r.changed):,} \\\\\n')
N.add('nGrantFilled', d.loc['grant_doc_num', 'filled'])
N.pct('agreeGrant', d.loc['grant_doc_num', 'share_equal'], 2)
ad = v('documentid_admin_rows').set_index('column')
N.add('nAdminRows', ad.iloc[0]['n'])
N.pct('agreeAdminAppl', ad.loc['admin_appl_id_for_grant', 'share_equal'], 2)
N.pct('agreeAdminErr', ad.loc['error', 'share_equal'], 2)
N.write()
print('done')
