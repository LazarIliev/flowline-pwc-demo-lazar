"""Command line: python -m pc2dbt <file.xml> -o output/"""

import argparse

from pc2dbt.parse import parse_file
from pc2dbt.project import convert, write_project


def main(argv=None):
    """Run the converter. Returns 1 if any target was skipped, otherwise 0."""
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
    write_project(repository, models, args.output, args.database)

    print(f"Converted {len(models)} of {len(models) + len(skipped)} targets into {args.output}")
    for model in models:
        print(f"  converted  {model.mapping}: {model.name}")
    for item in skipped:
        print(f"  SKIPPED    {item.mapping}: {item.target.lower()} ({item.reason})")
    return 1 if skipped else 0
