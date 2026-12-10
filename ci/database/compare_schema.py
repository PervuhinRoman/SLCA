"""Compare PostgreSQL schema dumps independently of statement order and formatting."""

import argparse
from collections import Counter
from pathlib import Path

from check_sql import dump_statements
from pglast import parse_sql
from pglast.stream import RawStream


def load_schema(path: Path) -> Counter[str]:
    sql = dump_statements(path.read_text(encoding="utf-8"))
    statements = Counter(RawStream()(entry.stmt) for entry in parse_sql(sql))
    if not statements:
        raise ValueError(f"{path.name} contains no SQL statements")
    return statements


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("actual", type=Path)
    args = parser.parse_args()
    reference = load_schema(args.reference)
    actual = load_schema(args.actual)
    if reference != actual:
        print(f"Schema mismatch: missing={(reference - actual).total()}, extra={(actual - reference).total()}")
        return 1
    print(f"Schemas match: {actual.total()} SQL statements")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
