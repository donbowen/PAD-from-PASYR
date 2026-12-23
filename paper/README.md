# Technical report: PAD 1980–2025 and the Compustat link

`main.tex` is a short working paper. It documents this repository's rebuild of the USPTO
Patent Assignment Dataset, shows how closely the rebuild reproduces the 2023 PAD release,
describes the data through 2025, and documents the companion dataset that links patent sales
to Compustat firms (gvkeys). `main.pdf` is the compiled report.

## Layout

```
main.tex, references.bib   the paper
numbers/*.tex              numbers quoted in the text, as \newcommand macros (generated)
tables/*.tex, *.csv        table bodies and the series behind each figure (generated)
figures/*.pdf              figures (generated; .png previews are not in git)
code/                      the scripts that generate numbers/, tables/ and figures/
data/                      local inputs and caches (not in git)
```

Numbers that these scripts compute reach the prose as macros in `numbers/`, so rerunning the code
and LaTeX updates them. Numbers from other sources are typed in `main.tex` and must be updated by
hand: build and validation details from the main README (Sections 2 and 3), the precision figures
from the link's `scores_v2.md` (Section 5 and `PREC` in `03_link.py`), and the comparison figures
from Bowen (2016) (Section 6).

Statistics on sales leave out transfers within a corporate group (`within_group()` in
`code/common.py`). `sales_link()` first gives each firm one gvkey, because the link sometimes uses
two for the same company. The link's released files keep these transfers and the original gvkeys.

Figures use the Okabe-Ito colorblind-safe palette and have no legends. `label_ends()` in
`code/common.py` names each line where it ends.

## Inputs

| input | where to get it | env variable (default) |
| --- | --- | --- |
| the six drop-in tables (`*.parquet`) | release `2026.04-dropin`, or `code/` in this repo | `PAD_DIR` (`outputs/`) |
| the "all" version (`outputs/all/`) | run `code/03_universe.py`; not released | `PAD_ALL_DIR` (`$PAD_DIR/all`) |
| `pad_transactions_gvkey`, `pad_transactions_long` (`.csv` or `.csv.zip`) | gvkey link, release v2.1 | `LINK_DIR` (`paper/data/link/`) |
| PatentsView `g_patent.tsv.zip` | <https://s3.amazonaws.com/data.patentsview.org/download/g_patent.tsv.zip> | `G_PATENT` (`paper/data/`) |
| `KPSS_2024.dta` (patent → permno) | `KPSS_2024.zip` from Kogan, Papanikolaou, Seru and Stoffman: <https://github.com/KPSS2017/Technological-Innovation-Resource-Allocation-and-Growth-Extended-Data/raw/refs/heads/master/KPSS_2024.zip> | `KPSS` (`paper/data/`) |
| `compustat_funda.dta` | `code/00_get_compustat.do` (WRDS; licensed, never commit it) | `COMPUSTAT` (`paper/data/`) |

`02_validation.py` needs none of these: it reads `outputs/validation/*.csv`, which git tracks.

## Build

```
cd paper
StataMP-64.exe /e do code/00_get_compustat.do     # once; needs WRDS
python code/run_all.py                            # figures, tables, numbers, then latexmk
```

Python 3.10+ with `polars`, `pandas`, `pyarrow` and `matplotlib`. LaTeX with `latexmk`,
`natbib`, `booktabs`, `tabularx` and the `elsarticle-harv` bibliography style.

The report was built from the released files: the six parquet files match the release's
`SHA256SUMS.txt`, and the three gvkey-link files match release v2.1 byte for byte.
