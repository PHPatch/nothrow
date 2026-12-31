import argparse
import json
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .feed import _read_series_details
from .sample import write_sample


def _series_paths(data):
    root = Path(data)
    league = root / "lol"
    if league.is_dir():
        root = league
    return sorted(
        path
        for path in root.rglob("events_*_grid.jsonl*")
        if path.name.endswith(".jsonl") or path.name.endswith(".jsonl.zst")
    )


def _read_all(paths):
    if not paths:
        return [], {"invalid_series": 0, "no_winner": 0, "short": 0}

    workers = min(len(paths), os.cpu_count() or 1)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_read_series_details, paths))

    records = []
    dropped = {"invalid_series": 0, "no_winner": 0, "short": 0}
    for series_records, series_dropped in results:
        records.extend(series_records)
        for reason in dropped:
            dropped[reason] += series_dropped[reason]
    return records, dropped


def _write_records(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")


def _summary(records, path_count, dropped):
    noun = "game" if len(records) == 1 else "games"
    print(
        f"Wrote {len(records)} {noun} from {path_count} series; dropped "
        f"{dropped['invalid_series']} invalid series, {dropped['no_winner']} games without a winner, "
        f"and {dropped['short']} games shorter than 15 minutes."
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Normalize League match series into NoThrow game records.")
    parser.add_argument("--data", default="../stl-hackathon-2026-grid-starter", help="dataset root containing lol/ series feeds")
    parser.add_argument("--sample", action="store_true", help="ingest the deterministic invented sample feeds")
    args = parser.parse_args(argv)

    if args.sample:
        with tempfile.TemporaryDirectory(prefix="nothrow-sample-") as temporary:
            write_sample(temporary)
            paths = _series_paths(temporary)
            records, dropped = _read_all(paths)
        output = Path("cache/sample-games.jsonl")
    else:
        paths = _series_paths(args.data)
        records, dropped = _read_all(paths)
        output = Path("cache/games.jsonl")

    _write_records(output, records)
    _summary(records, len(paths), dropped)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())