"""Snapshot GitHub release asset download counts (standard library only)."""
import csv
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

OUT = Path("download-stats")
ASSET_FIELDS = ["snapshot_utc", "release_id", "release_tag", "release_published_at",
                "asset_id", "asset_name", "asset_created_at", "size_bytes",
                "is_dataset", "download_count", "new_downloads", "status"]
TIME_FIELDS = ["snapshot_utc", "interval_start_utc", "current_assets",
               "observed_all_downloads", "observed_dataset_downloads",
               "new_all_downloads", "new_dataset_downloads", "counter_decreases"]
PERIOD_FIELDS = ["period", "period_start_utc", "intervals_observed",
                 "new_all_downloads", "new_dataset_downloads"]

def read_csv(name):
    path = OUT / name
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def write_csv(name, fields, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

def pages(url):
    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "PAD-release-download-history"}
    token = os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    while url:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=60) as response:
            rows = json.load(response)
            links = response.headers.get("Link", "")
        if not isinstance(rows, list):
            raise ValueError("Expected a GitHub API list")
        yield from rows
        url = None
        for link in links.split(","):
            if 'rel="next"' in link:
                url = link.split(";")[0].strip().strip("<>")
                break

def collect():
    repo = os.environ.get("GITHUB_REPOSITORY", "donbowen/PAD-from-PASYR")
    base = f"https://api.github.com/repos/{repo}/releases"
    assets = []
    seen = set()
    for release in pages(base + "?per_page=100"):
        if release["draft"]:
            continue
        for a in pages(f"{base}/{release['id']}/assets?per_page=100"):
            if a["id"] in seen:
                raise ValueError(f"Duplicate asset ID from API: {a['id']}")
            seen.add(a["id"])
            assets.append({
                "release_id": str(release["id"]),
                "release_tag": release["tag_name"],
                "release_published_at": release.get("published_at") or "",
                "asset_id": str(a["id"]),
                "asset_name": a["name"],
                "asset_created_at": a["created_at"],
                "size_bytes": str(a["size"]),
                "is_dataset": str(int(a["name"].lower().endswith(
                    (".csv.zip", ".dta.zip", ".parquet")))),
                "download_count": str(a["download_count"]),
            })
    return assets

def record(assets, stamp, history, timeline):
    """Compute changes from maximum previously observed counter per asset ID."""
    prior = timeline[-1]["snapshot_utc"] if timeline else ""
    if prior and stamp <= prior:
        raise ValueError("Snapshot timestamps must be strictly increasing")
    maxima = {}
    for row in history:
        aid = row["asset_id"]
        if aid not in maxima or int(row["download_count"]) >= int(maxima[aid]["download_count"]):
            maxima[aid] = row
        # Keep latest dataset classification even if the counter went backwards.
        else:
            maxima[aid] = {**maxima[aid], "is_dataset": row["is_dataset"]}
    previous_ids = {r["asset_id"] for r in history if r["snapshot_utc"] == prior}
    added, dataset_added, decreases = 0, 0, 0
    for asset in sorted(assets, key=lambda a: (a["release_tag"], a["asset_name"], a["asset_id"])):
        aid = asset["asset_id"]
        count = int(asset["download_count"])
        old = maxima.get(aid)
        change = None
        if old is not None:
            delta = count - int(old["download_count"])
            change = max(0, delta)
            status = "counter_below_maximum" if delta < 0 else (
                "resumed" if aid not in previous_ids else "observed")
            decreases += int(delta < 0)
        elif prior and asset["asset_created_at"] >= prior:
            change, status = count, "new_asset"
        else:
            status = "baseline" if not prior else "late_discovered_baseline"
        row = {**asset, "snapshot_utc": stamp,
               "new_downloads": "" if change is None else str(change), "status": status}
        history.append(row)
        if old is None or count >= int(old["download_count"]):
            maxima[aid] = row
        else:
            maxima[aid] = {**old, "is_dataset": row["is_dataset"]}
        if change is not None:
            added += change
            dataset_added += change * int(asset["is_dataset"])
    # Retain last observed maxima of deleted assets (unknown later downloads excluded).
    total = sum(int(r["download_count"]) for r in maxima.values())
    datasets = sum(int(r["download_count"]) * int(r["is_dataset"]) for r in maxima.values())
    timeline.append({
        "snapshot_utc": stamp, "interval_start_utc": prior,
        "current_assets": len(assets), "observed_all_downloads": total,
        "observed_dataset_downloads": datasets,
        "new_all_downloads": added if prior else "",
        "new_dataset_downloads": dataset_added if prior else "",
        "counter_decreases": decreases,
    })

def periods(timeline):
    # Attribute interval totals to observation date, not inferred download timestamps.
    bins = defaultdict(lambda: [0, 0, 0])
    for row in timeline:
        if not row["interval_start_utc"]:
            continue
        day = datetime.fromisoformat(row["snapshot_utc"].replace("Z", "+00:00")).date()
        week = day.fromordinal(day.toordinal() - day.weekday())
        for period, start in [("day", day), ("week", week), ("month", day.replace(day=1))]:
            cell = bins[(period, start.isoformat())]
            cell[0] += 1
            cell[1] += int(row["new_all_downloads"])
            cell[2] += int(row["new_dataset_downloads"])
    return [{"period": period, "period_start_utc": day, "intervals_observed": n,
             "new_all_downloads": a, "new_dataset_downloads": d}
            for (period, day), (n, a, d) in sorted(bins.items())]

def render_chart(timeline):
    """Self-contained SVG for GitHub Markdown; no plotting library required."""
    w, h, left, right = 900, 490, 74, 866
    blue, muted, grid, fg = "#1769aa", "#637083", "#e1e7ef", "#182534"
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title">',
           '<title id="title">PAD release dataset file downloads over time</title>',
           f'<rect width="{w}" height="{h}" fill="#fff" rx="12"/>']
    def txt(x, y, s, size=13, color=fg, anchor="start", weight="normal"):
        svg.append(f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{escape(str(s))}</text>')
    def line(x1, y1, x2, y2, color=grid, width=1):
        svg.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}" stroke-width="{width}"/>')
    now = timeline[-1]
    txt(28, 33, "PAD dataset downloads", 23, weight="bold")
    txt(28, 56, "GitHub release asset counts • dataset files only • UTC", 13, muted)
    txt(right, 34, f"{int(now['observed_dataset_downloads']):,}", 25, blue, "end", "bold")
    txt(right, 55, "Total observed downloads", 12, muted, "end")
    times = [datetime.fromisoformat(r["snapshot_utc"].replace("Z", "+00:00")).timestamp() for r in timeline]
    span = times[-1] - times[0]
    def x(i):
        return left + (right-left) * ((times[i]-times[0])/span if span else 0)
    def axis(values, top, bottom, label):
        txt(28, top-13, label, 14, weight="bold")
        step = max(1, math.ceil(max(values, default=0)/4))
        peak = step * 4
        for k in range(5):
            y = bottom - (bottom-top)*k/4
            line(left, y, right, y)
            txt(left-8, y+4, f"{k*step:,}", 11, muted, "end")
        return lambda v: bottom - (bottom-top)*v/peak
    cumulative = [int(r["observed_dataset_downloads"]) for r in timeline]
    y = axis(cumulative, 105, 234, "Cumulative observed file downloads")
    coords = " ".join(f"{x(i):.2f},{y(v):.2f}" for i, v in enumerate(cumulative))
    svg.append(f'<polyline points="{coords}" fill="none" stroke="{blue}" stroke-width="3" stroke-linejoin="round"/>')
    svg.append(f'<circle cx="{x(len(cumulative)-1):.2f}" cy="{y(cumulative[-1]):.2f}" r="4" fill="{blue}"/>')
    if len(timeline) == 1:
        txt((left+right)/2, 165, "Baseline recorded; history begins here.", 14, muted, "middle")
    intervals = [int(r["new_dataset_downloads"]) if r["interval_start_utc"] else 0 for r in timeline]
    y2 = axis(intervals, 302, 411, "New downloads between snapshots")
    if len(timeline) == 1:
        txt((left+right)/2, 355, "Waiting for the next snapshot.", 14, muted, "middle")
    for i in range(1, len(timeline)):
        # Marks show interval totals at their observation time, including missed days.
        line(x(i), y2(0), x(i), y2(intervals[i]), blue, 3)
        svg.append(f'<circle cx="{x(i):.2f}" cy="{y2(intervals[i]):.2f}" r="2.4" fill="{blue}"/>')
    ticks = sorted({round(k*(len(timeline)-1)/4) for k in range(5)})
    last_x = -1000
    for i in ticks:
        if i != ticks[-1] and x(i) - last_x < 115:
            continue
        if i != ticks[-1] and x(ticks[-1])-x(i) < 115:
            continue
        ts = timeline[i]["snapshot_utc"]
        label = ts[:16].replace("T", " ") if span < 86400 and len(timeline)>1 else ts[:10]
        txt(x(i), 431, label, 11, muted, "end" if x(i)>right-70 else "start")
        last_x = x(i)
    txt(28, 462, "Initial counts are a baseline, not new downloads. Intervals may span multiple days.", 12, muted)
    txt(28, 478, "Counts are files, not unique users or complete dataset downloads.", 12, muted)
    svg.append("</svg>")
    (OUT / "downloads.svg").write_text("\n".join(svg)+"\n", encoding="utf-8")

def main():
    # Fetch all pages before modifying files; an API error must not become a zero snapshot.
    assets = collect()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    OUT.mkdir(parents=True, exist_ok=True)
    history, timeline = read_csv("assets.csv"), read_csv("timeline.csv")
    record(assets, stamp, history, timeline)
    write_csv("assets.csv", ASSET_FIELDS, history)
    write_csv("timeline.csv", TIME_FIELDS, timeline)
    write_csv("periods.csv", PERIOD_FIELDS, periods(timeline))
    render_chart(timeline)
    print(f"Recorded {len(assets)} assets at {stamp}")

if __name__ == "__main__":
    main()
