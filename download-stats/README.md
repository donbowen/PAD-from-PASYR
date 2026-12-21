# Release download history

The [daily workflow](../.github/workflows/release-downloads.yml) snapshots the GitHub Releases API at approximately 05:23 UTC each day. It can also be run manually from the repository's Actions tab. There is no external service.

![Dataset file downloads timeline](downloads.svg)

| File | Contents |
| --- | --- |
| [assets.csv](assets.csv) | One row per asset per snapshot: stable asset and release IDs, filenames, release/upload dates, bytes, cumulative downloads and observed increments. |
| [timeline.csv](timeline.csv) | One row per snapshot: current asset count, cumulative observed downloads, increment since the prior snapshot, and counter anomalies. |
| [periods.csv](periods.csv) | Observed increments grouped by UTC day, Monday-start week, and month of the snapshot. |

## Interpretation

- The initial snapshot records existing counts as a **baseline**. It does not assign those downloads to the collection date. GitHub cannot provide historical daily download events.
- The chart counts dataset files (.csv.zip, .dta.zip, and .parquet); the CSVs also cover other attached assets such as SHA256SUMS.txt. Automatically generated source archives and drafts are excluded.
- One download means one file download counted by GitHub; it is not a unique visitor, researcher, or download of all six tables.
- Counters are tracked by stable asset ID. A newly uploaded asset starts at zero if its creation time is at or after the previous snapshot. An older asset first observed later is baselined. A deleted asset's maximum recorded count is retained. If a counter decreases, increments are suppressed until it exceeds the previous maximum.
- Period totals are grouped by the date on which the increment was observed; they are **not exact calendar-period event counts**. Delayed or missed runs can create intervals exceeding a day. The raw timestamps permit alternative aggregations.
- As with any GitHub scheduled workflow, check Actions periodically for failures or automatic inactivity-based disabling.

The tracker is implemented in [code/track_release_downloads.py](../code/track_release_downloads.py), using only Python's standard library.
