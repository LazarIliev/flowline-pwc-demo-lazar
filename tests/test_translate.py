"""One section per transformation type. Generated SQL is run in DuckDB on tiny data."""

import re
from pathlib import Path

import duckdb
import pytest

from pc2dbt.parse import parse_file
from pc2dbt.project import convert
from pc2dbt.translate import sort_keys

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "shipping.xml"


@pytest.fixture
def repository():
    return parse_file(FIXTURE)


def transformation(repository, name):
    """Find a transformation in any mapping, so a test can change it."""
    return next(m.transformations[name] for m in repository.mappings if name in m.transformations)


def port(repository, transformation_name, port_name):
    ports = transformation(repository, transformation_name).ports
    return next(p for p in ports if p.name == port_name)


def sql_for(repository, name):
    models, skipped = convert(repository)
    found = {m.name: m.sql for m in models}
    assert name in found, [s.reason for s in skipped if s.target.lower() == name]
    return found[name]


def reason_for(repository, name):
    """Why a target was skipped."""
    _, skipped = convert(repository)
    return next(s.reason for s in skipped if s.target.lower() == name)


def run(repository, name):
    """Build one model against tiny tables and return its rows, sorted."""
    db = duckdb.connect()
    db.execute(
        "create table parcels (parcel_no text, hub text, sender text, weight_g int, fee int)"
    )
    db.execute(
        """insert into parcels values
            ('P1', 'north', 'Ann', 12000, 10),
            ('P2', 'north', 'Ann', 500, 4),
            ('P3', 'lost', 'Bob', null, 6),  -- no such hub
            ('P4', null, 'Cat', 10000, 2)"""
    )
    db.execute("create table hubs (hub text, sender text)")
    db.execute("insert into hubs values ('north', 'Nia'), ('empty', 'Eve')")  # 'empty': no parcels
    # What dbt would do: replace {{ source('post', 'parcels') }} with the table.
    sql = re.sub(r"\{\{ source\('\w+', '(\w+)'\) \}\}", r"\1", sql_for(repository, name))
    return sorted(db.execute(sql).fetchall(), key=str)


def test_only_the_stateful_target_is_skipped(repository):
    _, skipped = convert(repository)

    assert [s.target for s in skipped] == ["NUMBERED"]


# Expression


def test_expression_inlines_variables_and_renames_through_connectors(repository):
    assert run(repository, "priced") == [
        ("P1", 12.0, 15),  # over 10 kg: surcharge of 5
        ("P2", 0.5, 4),
        ("P3", None, 6),
        ("P4", 10.0, 2),
    ]
    sql = sql_for(repository, "priced")
    assert "parcel_no as parcel_id" in sql
    assert "v_" not in sql  # variables leave no trace of their own


def test_variable_that_reads_itself_is_stateful(repository):
    assert reason_for(repository, "numbered") == (
        "EXP_NUMBER: stateful variable port: v_SEQ reads itself, "
        "and is not a counter of the form IIF(condition, v_SEQ + 1, 1)"
    )


def test_variable_that_reads_one_below_it_is_stateful(repository):
    # v_KG is above v_SURCHARGE, so it would see the previous row's surcharge.
    port(repository, "EXP_PRICE", "v_KG").expression = "GRAMS / 1000 + v_SURCHARGE"
    port(repository, "EXP_PRICE", "v_SURCHARGE").expression = "5"

    assert "stateful variable port: v_KG reads v_SURCHARGE" in reason_for(repository, "priced")


def test_statefulness_ignores_upper_and_lower_case(repository):
    port(repository, "EXP_NUMBER", "v_SEQ").expression = "V_SEQ + 1"

    assert "stateful variable port" in reason_for(repository, "numbered")


def test_aggregate_function_in_expression_is_unsupported(repository):
    port(repository, "EXP_PRICE", "TOTAL_FEE").expression = "SUM(FEE_IN)"

    assert "EXP_PRICE.TOTAL_FEE: aggregate function" in reason_for(repository, "priced")


def test_unknown_function_says_where_it_is(repository):
    port(repository, "EXP_PRICE", "TOTAL_FEE").expression = "SOUNDEX(FEE_IN)"

    assert reason_for(repository, "priced") == "EXP_PRICE.TOTAL_FEE: unsupported function SOUNDEX"


# Filter


def test_filter_keeps_matching_rows_only(repository):
    # 'WEIGHT_KG > 10': P4 is exactly 10 and P3's weight is NULL, so both are dropped.
    assert run(repository, "heavy") == [("P1", 12.0)]
    assert "where weight_kg > 10" not in sql_for(repository, "heavy")  # uses upstream name
    assert "where kg > 10" in sql_for(repository, "heavy")


# Aggregator


def test_aggregator_groups_by_its_group_ports(repository):
    # hub, COUNT(*), COUNT(weight), SUM(IIF(heavy)), SUM(fee) / COUNT(*)
    assert run(repository, "hub_totals") == [
        ("lost", 1, 0, 0, 6.0),
        ("north", 2, 2, 1, 7.0),
        (None, 1, 1, 0, 2.0),
    ]


@pytest.mark.parametrize(
    "expression, problem",
    [
        ("FEE", "FEE is neither grouped by nor aggregated"),
        ("SUM(FEE) + WEIGHT_G", "WEIGHT_G is neither grouped by nor aggregated"),
        ("MAX(COUNT(FEE))", "an aggregate function inside another one"),
    ],
)
def test_aggregator_output_that_sql_cannot_reproduce(repository, expression, problem):
    port(repository, "AGG_HUB", "PARCELS").expression = expression

    assert problem in reason_for(repository, "hub_totals")


def test_aggregator_may_use_a_group_port_outside_a_function(repository):
    port(repository, "AGG_HUB", "PARCELS").expression = "IIF(ISNULL(HUB_CODE), 0, COUNT(*))"

    assert [row[1] for row in run(repository, "hub_totals")] == [1, 2, 0]


def test_aggregator_without_group_ports_is_unsupported(repository):
    port(repository, "AGG_HUB", "HUB_CODE").expression_type = ""

    assert "without group-by ports" in reason_for(repository, "hub_totals")


# Sorter


def test_sorter_distinct_looks_at_every_port_even_unconnected_ones(repository):
    # Only HUB goes to the target, but duplicates are judged on (HUB, SENDER),
    # so P1 and P2 (north, Ann) become one row.
    assert run(repository, "routes") == [("lost",), ("north",), (None,)]
    assert "select distinct" in sql_for(repository, "routes")


def test_sorter_without_distinct_passes_every_row_through(repository):
    transformation(repository, "SRT_ROUTES").attributes["Distinct"] = "NO"

    assert len(run(repository, "routes")) == 4


def test_sorter_keys_are_available(repository):
    assert sort_keys(transformation(repository, "SRT_ROUTES")) == [("HUB", "ASCENDING")]


# Joiner


def test_master_outer_join_keeps_every_detail_row(repository):
    # Every parcel is kept. The hub with no parcels (master side) is dropped.
    assert run(repository, "all_parcels") == [
        ("P1", "Ann", "Nia"),
        ("P2", "Ann", "Nia"),
        ("P3", "Bob", None),
        ("P4", "Cat", None),
    ]


def test_normal_join_keeps_matching_rows_only(repository):
    assert run(repository, "matched_parcels") == [("P1", "Ann", "Nia"), ("P2", "Ann", "Nia")]


@pytest.mark.parametrize(
    "join_type, parcels",
    [
        ("Detail Outer Join", [None, "P1", "P2"]),  # None: the hub without parcels
        ("Full Outer Join", [None, "P1", "P2", "P3", "P4"]),
    ],
)
def test_other_outer_joins(repository, join_type, parcels):
    transformation(repository, "JNR_ALL").attributes["Join Type"] = join_type

    assert sorted((row[0] for row in run(repository, "all_parcels")), key=str) == sorted(
        parcels, key=str
    )


def test_join_condition_with_two_comparisons(repository):
    attributes = transformation(repository, "JNR_ALL").attributes
    attributes["Join Condition"] = "HUB1 = HUB AND SENDER1 = SENDER"

    assert "on master.hub = detail.hub and master.sender = detail.sender" in sql_for(
        repository, "all_parcels"
    )


@pytest.mark.parametrize("condition", ["HUB1 > HUB", "HUB = SENDER", "HUB1 = 'north'"])
def test_join_condition_we_do_not_understand_is_unsupported(repository, condition):
    transformation(repository, "JNR_ALL").attributes["Join Condition"] = condition

    assert "JNR_ALL: join condition" in reason_for(repository, "all_parcels")


# Options we do not translate must be reported, never ignored


@pytest.mark.parametrize(
    "name, setting, value, target",
    [
        ("EXP_PRICE", "Some New Option", "YES", "priced"),
        ("FIL_HEAVY", "Some New Option", "YES", "heavy"),
        ("AGG_HUB", "Transformation Scope", "Transaction", "hub_totals"),
        ("SRT_ROUTES", "Merge Only", "YES", "routes"),
        ("JNR_ALL", "Case Sensitive String Comparison", "NO", "all_parcels"),
        ("JNR_ALL", "Join Type", "Sideways Join", "all_parcels"),
    ],
)
def test_unsupported_setting_is_reported(repository, name, setting, value, target):
    transformation(repository, name).attributes[setting] = value

    assert value in reason_for(repository, target)


def test_distinct_that_ignores_case_is_unsupported(repository):
    transformation(repository, "SRT_ROUTES").attributes["Case Sensitive"] = "NO"

    assert "ignores upper and lower case" in reason_for(repository, "routes")


@pytest.mark.parametrize("default", ["0", "ERROR('transformation error')"])
def test_default_value_on_an_input_port_is_reported(repository, default):
    port(repository, "EXP_PRICE", "FEE_IN").default_value = default

    assert "port FEE_IN has default value" in reason_for(repository, "priced")


def test_default_value_on_an_output_port_is_only_used_on_errors(repository):
    port(repository, "EXP_PRICE", "TOTAL_FEE").default_value = "0"

    assert run(repository, "priced")
