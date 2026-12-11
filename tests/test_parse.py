from pathlib import Path

from pc2dbt.parse import parse_file

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "library.xml"


def test_real_export_has_three_mappings_and_sixteen_targets():
    repository = parse_file(ROOT / "FLOWLINE_DEMO_JAFFLESHOP.xml")

    assert len(repository.mappings) == 3
    assert len(repository.targets) == 16
    written = [i for m in repository.mappings for i in m.instances.values() if i.kind == "TARGET"]
    assert len(written) == 16


def test_real_export_keeps_what_later_milestones_need():
    repository = parse_file(ROOT / "FLOWLINE_DEMO_JAFFLESHOP.xml")
    transformations = [t for m in repository.mappings for t in m.transformations.values()]
    ports = [p for t in transformations for p in t.ports]

    router = next(t for t in transformations if t.type == "Router")
    assert any(g.expression for g in router.groups)
    assert any(p.ref_field for p in router.ports)
    union = next(t for t in transformations if t.template == "Union Transformation")
    assert union.field_dependencies
    assert any(p.is_sort_key for p in ports)
    assert any(p.expression_type == "GROUPBY" for p in ports)
    assert any(p.port_type == "LOCAL VARIABLE" for p in ports)
    assert [v.name for m in repository.mappings for v in m.variables] == ["$$RUN_DATE"]


def test_fixture_mapping():
    repository = parse_file(FIXTURE)
    mapping = repository.mappings[0]

    assert repository.sources["BOOKS"].owner == "LIB"
    assert [c.name for c in repository.targets["CATALOGUE"].columns] == [
        "CATALOGUE_ID",
        "BOOK_TITLE",
        "NOTES",
        "ORDER",
    ]
    assert [p.name for p in mapping.transformations["SQ_BOOKS"].ports] == [
        "BOOK_REF",
        "TITLE",
        "SHELF",
        "ORDER",
    ]
    assert mapping.instances["SQ_BOOKS"].associated_sources == ["BOOKS"]
    assert mapping.instances["CATALOGUE"].attributes == {"Pre SQL": "TRUNCATE TABLE PUB.CATALOGUE"}
    assert len(mapping.incoming("SQ_BOOKS")) == 4
    assert mapping.variables[0].default == "01/01/2020 00:00:00"
