"""Command line: python -m pc2dbt <file.xml> -o output/"""

import argparse

from pc2dbt.parse import parse_file
from pc2dbt.project import convert, write_project
from pc2dbt.report import outcome


def main(argv=None):
    """Run the converter. Returns 1 if any target was skipped, otherwise 0.

    Warnings alone do not make the run fail (ADR 0006).
    """
    parser = argparse.ArgumentParser(
        prog="pc2dbt", description="Convert a PowerCenter XML export into a dbt project."
    )
    parser.add_argument("xml_file", help="PowerCenter XML export")
    parser.add_argument("-o", "--output", required=True, help="folder for the dbt project")
    parser.add_argument(
        "--database",
        default="data/warehouse.duckdb",
        help="DuckDB file the dbt project reads from and builds into (default: %(default)s)",
    )
    args = parser.parse_args(argv)

    repository = parse_file(args.xml_file)
    models, skipped = convert(repository)
    write_project(repository, models, skipped, args.output, args.database)

    print(f"Converted {len(models)} of {len(models) + len(skipped)} targets into {args.output}")
    for model in models:
        note = " (with warnings)" if outcome(model) != "converted" else ""
        print(f"  converted  {model.mapping}: {model.name}{note}")
    for item in skipped:
        print(f"  SKIPPED    {item.mapping}: {item.target.lower()} ({item.reason})")
    print(f"See {args.output.rstrip('/')}/conversion_report.md")
    return 1 if skipped else 0
