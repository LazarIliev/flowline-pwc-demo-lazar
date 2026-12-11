"""An instance that refers to something we cannot find is reported, not a crash (ADR 0006)."""

from pathlib import Path

import pytest

from pc2dbt.cli import main
from pc2dbt.parse import Connector, parse_file
from pc2dbt.project import convert

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "bakery.xml"


def test_reusable_transformation_is_reported_and_other_targets_still_convert(tmp_path):
    exit_code = main([str(FIXTURE), "-o", str(tmp_path)])

    assert exit_code == 1
    assert [p.name for p in tmp_path.glob("models/*/*.sql")] == ["sales_copy.sql"]
    report = (tmp_path / "conversion_report.md").read_text()
    assert (
        "- **taxed_sales** (m_SALES): EXP_TAX: transformation RE_ADD_TAX is not defined "
        "in the mapping (reusable transformations are not supported)"
    ) in report
    assert "- **tax_list** (m_TOTALS): upstream taxed_sales was skipped" in report


# Each function breaks the part of the fixture that SALES_COPY depends on.


def make_it_a_mapplet(repository, mapping):
    instance = mapping.instances["SQ_SALES"]
    instance.kind, instance.type = "MAPPLET", "Mapplet"


def lose_the_source_definition(repository, mapping):
    del repository.sources["SALES"]  # what a shortcut to a source looks like to us


def lose_the_target_definition(repository, mapping):
    del repository.targets["SALES_COPY"]


def connect_from_an_unknown_instance(repository, mapping):
    mapping.connectors.append(Connector("GHOST", "ID", "SALES_COPY", "ID"))


def read_an_unknown_source_instance(repository, mapping):
    mapping.instances["SQ_SALES"].associated_sources = ["GHOST"]


@pytest.mark.parametrize(
    "break_it, reason",
    [
        (make_it_a_mapplet, "SQ_SALES: Mapplet instances are not supported"),
        (lose_the_source_definition, "SALES: source definition SALES is not in the export"),
        (
            lose_the_target_definition,
            "SALES_COPY: target definition SALES_COPY is not in the export",
        ),
        (
            connect_from_an_unknown_instance,
            "GHOST: the mapping refers to this instance but does not have it",
        ),
        (
            read_an_unknown_source_instance,
            "GHOST: the mapping refers to this instance but does not have it",
        ),
    ],
)
def test_other_missing_references_are_reported(break_it, reason):
    repository = parse_file(FIXTURE)
    break_it(repository, repository.mappings[0])

    _, skipped = convert(repository)

    assert ("SALES_COPY", reason) in [(s.target, s.reason) for s in skipped]


def test_connector_to_an_unknown_instance_does_not_affect_any_target():
    repository = parse_file(FIXTURE)
    repository.mappings[0].connectors.append(Connector("SQ_SALES", "ID", "GHOST", "ID"))

    models, _ = convert(repository)

    assert [m.name for m in models] == ["sales_copy"]
