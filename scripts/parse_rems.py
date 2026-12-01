import argparse
import logging
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPOSITORY_ROOT / "src"
sys.path.insert(0, str(SOURCE_ROOT))

from weather.rems_ingestion import (  # noqa: E402
    RemsDataError,
    discover_sols,
    fixture_json,
    parse_weather_records,
)

FIXTURE_BATCH_SIZE = 100


def _batches(items: list[int], batch_size: int):
    for start in range(0, len(items), batch_size):
        yield items[start:start + batch_size]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse downloaded REMS products into range-based Django fixtures."
    )
    parser.add_argument(
        "--sol",
        type=int,
        nargs="+",
        help="Parse only these sols. By default, discover sol folders under --data-root.",
    )
    parser.add_argument(
        "--data-root",
        type=Path,
        default=REPOSITORY_ROOT / "data" / "sols",
        help="Directory containing per-sol product folders (default: data/sols).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=SOURCE_ROOT / "weather" / "fixtures",
        help="Directory for generated range fixtures.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace generated fixture files that already exist.",
    )
    args = parser.parse_args(argv)

    try:
        sols = args.sol if args.sol is not None else discover_sols(args.data_root)
    except RemsDataError as exc:
        parser.error(str(exc))
    if any(sol < 0 for sol in sols):
        parser.error("Sol numbers must be non-negative.")
    if len(set(sols)) != len(sols):
        parser.error("Sol numbers must be unique.")
    sols = sorted(sols)
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
        stream=sys.stdout,
    )

    batches = list(_batches(sols, FIXTURE_BATCH_SIZE))
    output_paths = [
        args.output_dir / f"weather_sol_{batch[0]:05d}_{batch[-1]:05d}.json"
        for batch in batches
    ]
    if not args.overwrite:
        existing_paths = [path for path in output_paths if path.exists()]
        if existing_paths:
            parser.error(
                "Output already exists; pass --overwrite to replace it: "
                + ", ".join(str(path) for path in existing_paths)
            )

    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for path, batch in zip(output_paths, batches):
            records = []
            for sol in batch:
                records.extend(
                    parse_weather_records(
                        args.data_root,
                        [sol],
                        logger=logging.getLogger("rems_ingestion"),
                    )
                )
            path.write_text(fixture_json(records), encoding="utf-8")
    except (OSError, RemsDataError) as exc:
        print(f"Could not generate REMS fixture: {exc}", file=sys.stderr)
        return 1

    for path in output_paths:
        print(f"Wrote fixture to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
