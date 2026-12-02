"""Export or verify H10a using locked H8 files; no database, HTTP or model calls."""
import argparse
import json

from src.collect.common import REPO_ROOT
from .pipeline import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    parser.add_argument("--config", default="config/trend_metrics.json")
    parser.add_argument("--output-dir", help="repository-relative directory under outputs/trend")
    args = parser.parse_args()
    try:
        result = run(REPO_ROOT, args.mode, args.config, args.output_dir)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
