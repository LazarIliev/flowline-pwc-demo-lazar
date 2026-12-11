"""Stateful variable ports. Generated SQL is run in DuckDB on a few gym visits."""

import re
from pathlib import Path

import duckdb
import pytest

from pc2dbt.parse import parse_file
from pc2dbt.translate import Unsupported, row_order
from test_translate import port, reason_for, sql_for, transformation

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gym.xml"


@pytest.fixture
def repository():
    return parse_file(FIXTURE)


# (visit number, member), in no particular order. Two visits have no member.
VISITS = [(4, "bob"), (1, "ann"), (6, None), (3, "ann"), (2, "bob"), (5, None)]


def visit_numbers(repository, visits=VISITS):
    """Build VISIT_LOG and return (visit number, member, last column), by member then visit."""
    db = duckdb.connect()
    db.execute("create table visits (visit_no int, member text, coach text)")
    db.executemany("insert into visits values (?, ?, 'kim')", visits)
    sql = re.sub(r"\{\{ source\('\w+', '(\w+)'\) \}\}", r"\1", sql_for(repository, "visit_log"))
    return db.execute(
        f"select visit_no, member, visit_number from ({sql}) "
        "order by member nulls last, visit_no"
    ).fetchall()


def swap_variable_ports(repository):
    """Put v_PREV_WHO above v_SEQ: the mistake that makes it hold the current row."""
    ports = transformation(repository, "EXP_NUMBER").ports
    names = [p.name for p in ports]
    first, second = names.index("v_SEQ"), names.index("v_PREV_WHO")
    ports[first], ports[second] = ports[second], ports[first]


def set_variables(repository, sequence, previous):
    port(repository, "EXP_NUMBER", "v_SEQ").expression = sequence
    port(repository, "EXP_NUMBER", "v_PREV_WHO").expression = previous


def test_counter_restarts_for_each_member_when_ports_are_in_the_right_order(repository):
    assert visit_numbers(repository) == [
        (1, "ann", 1),
        (3, "ann", 2),
        (2, "bob", 1),
        (4, "bob", 2),
        (5, None, 1),  # NULL = anything is not true, so the counter restarts...
        (6, None, 1),  # ...even when the previous member was NULL too
    ]


def test_counter_never_restarts_when_previous_value_is_assigned_first(repository):
    swap_variable_ports(repository)

    # The condition is now WHO = WHO, which only fails when WHO is NULL.
    assert visit_numbers(repository) == [
        (1, "ann", 1),
        (3, "ann", 2),
        (2, "bob", 3),  # a new member, but the count carries on
        (4, "bob", 4),
        (5, None, 1),
        (6, None, 1),
    ]


def test_counter_starts_at_one_even_if_the_first_condition_is_true(repository):
    swap_variable_ports(repository)

    # PowerCenter starts a numeric variable at 0, so the first row gets 0 + 1.
    assert visit_numbers(repository, [(1, "ann")]) == [(1, "ann", 1)]


def test_sorter_keys_are_followed_through_renames(repository):
    # MEMBER is called MEMBER1 after the Router; VISIT_ORDER is called VISIT_ORDER1.
    assert "order by member1 asc nulls last, visit_order1 asc nulls last" in sql_for(
        repository, "visit_log"
    )


def test_sorter_that_ignores_case_and_treats_nulls_as_low(repository):
    attributes = transformation(repository, "SRT_VISITS").attributes
    attributes.update({"Case Sensitive": "NO", "Null Treated Low": "YES"})

    sql = sql_for(repository, "visit_log")
    # Only the string key is upper-cased.
    assert "order by upper(member1) asc nulls first, visit_order1 asc nulls first" in sql


def test_descending_key_puts_low_nulls_last(repository):
    port(repository, "SRT_VISITS", "MEMBER").sort_direction = "DESCENDING"

    assert "order by member1 desc nulls first" in sql_for(repository, "visit_log")


# A variable that holds the previous row's value


def test_reading_a_variable_below_gives_the_previous_rows_value(repository):
    # v_SEQ now just reads v_PREV_WHO, which is set further down.
    set_variables(repository, "v_PREV_WHO", "WHO")
    port(repository, "EXP_NUMBER", "v_SEQ").datatype = "string"

    assert [row[2] for row in visit_numbers(repository)] == [
        "",  # the first row sees an empty string, not NULL
        "ann",
        "ann",
        "bob",
        "bob",
        None,  # the previous member really was NULL
    ]
    assert "lag(who" not in sql_for(repository, "visit_log")  # uses the upstream name
    assert "lag(member1, 1, '')" in sql_for(repository, "visit_log")


def test_previous_number_is_zero_on_the_first_row(repository):
    set_variables(repository, "v_PREV_WHO", "VISIT_NO")
    port(repository, "EXP_NUMBER", "v_PREV_WHO").datatype = "decimal"

    assert [row[2] for row in visit_numbers(repository)] == [0, 1, 3, 2, 4, 5]


# What is not supported


@pytest.mark.parametrize(
    "sequence, previous, problem",
    [
        ("v_SEQ + 1", "WHO", "v_SEQ reads itself"),
        ("IIF(v_PREV_WHO = WHO, v_SEQ + 2, 1)", "WHO", "v_SEQ reads itself"),
        ("IIF(v_PREV_WHO = WHO, v_SEQ + 1, 0)", "WHO", "v_SEQ reads itself"),
        ("IIF(v_SEQ > 3, v_SEQ + 1, 1)", "WHO", "v_SEQ reads itself"),
        ("IIF(v_PREV_WHO = WHO, v_SEQ + 1, 1)", "UPPER(WHO)", "not a plain copy of an input"),
        ("IIF(v_PREV_WHO = WHO, v_SEQ + 1, 1)", "v_SEQ", "not a plain copy of an input"),
    ],
)
def test_other_stateful_shapes_are_unsupported(repository, sequence, previous, problem):
    set_variables(repository, sequence, previous)

    assert problem in reason_for(repository, "visit_log")


@pytest.mark.parametrize("kind", ["Custom Transformation", "Joiner", "Aggregator"])
def test_no_row_order_after_a_union_joiner_or_aggregator(repository, kind):
    mapping = repository.mappings[0]
    mapping.instances["RTR_VISITS"].type = kind

    with pytest.raises(Unsupported, match="no known row order: rows come from RTR_VISITS"):
        row_order(mapping, mapping.instances["EXP_NUMBER"])


def test_no_row_order_without_a_sorter(repository):
    # Connect the Router straight to the Source Qualifier.
    mapping = repository.mappings[0]
    for connector in mapping.connectors:
        if connector.to_instance == "RTR_VISITS":
            connector.from_instance = "SQ_VISITS"
            connector.from_port = connector.from_port.replace("VISIT_ORDER", "VISIT_NO")
    mapping.connectors = [c for c in mapping.connectors if c.to_instance != "SRT_VISITS"]

    assert "rows come from SQ_VISITS (Source Qualifier), not from a Sorter" in reason_for(
        repository, "visit_log"
    )


def test_no_row_order_if_a_sort_key_is_dropped_on_the_way(repository):
    mapping = repository.mappings[0]
    mapping.connectors = [c for c in mapping.connectors if c.from_port != "VISIT_ORDER1"]

    assert "sort key VISIT_ORDER of SRT_VISITS is not passed on by RTR_VISITS" in reason_for(
        repository, "visit_log"
    )
