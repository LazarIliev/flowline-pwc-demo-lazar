"""Router and Union. Generated SQL is run in DuckDB on a handful of help desk tickets."""

import re
from pathlib import Path

import duckdb
import pytest

from pc2dbt.parse import parse_file
from test_translate import port, reason_for, sql_for, transformation

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "helpdesk.xml"


@pytest.fixture
def repository():
    return parse_file(FIXTURE)


def run(repository, name):
    """Build one model against tiny tables and return its rows, sorted."""
    db = duckdb.connect()
    db.execute("create table tickets (ticket_no text, subject text, priority int, age_days int)")
    db.execute(
        """insert into tickets values
            ('T1', 'fire', 5, 30),      -- urgent and stale
            ('T2', 'login', 3, 1),      -- urgent
            ('T3', 'typo', 1, 10),      -- stale
            ('T4', 'colour', 1, 2),     -- neither
            ('T5', 'blank', null, 2),   -- neither: NULL >= 3 is not true
            ('T6', 'undated', 1, null), -- neither: NULL > 7 is not true
            ('T7', 'dusty', null, 20)   -- stale, although the other condition is NULL"""
    )
    db.execute("create table calls (caller text, summary text, call_id text)")
    db.execute("insert into calls values ('Ann', 'printer', 'C1')")
    # What dbt would do: replace {{ source('desk', 'tickets') }} with the table.
    sql = re.sub(r"\{\{ source\('\w+', '(\w+)'\) \}\}", r"\1", sql_for(repository, name))
    return sorted(db.execute(sql).fetchall(), key=str)


def ids(rows):
    return [row[0] for row in rows]


def router_group(repository, name):
    groups = transformation(repository, "RTR_TRIAGE").groups
    return next(g for g in groups if g.name == name)


# Router


def test_row_that_meets_two_conditions_goes_to_both_groups(repository):
    assert ids(run(repository, "urgent_tickets")) == ["T1", "T2"]
    assert ids(run(repository, "stale_tickets")) == ["T1", "T3", "T7"]


def test_default_group_takes_rows_meeting_no_condition_including_null_ones(repository):
    assert run(repository, "other_tickets") == [
        ("T4", "colour"),
        ("T5", "blank"),
        ("T6", "undated"),
    ]


def test_one_cte_per_group_that_is_read(repository):
    sql = sql_for(repository, "urgent_tickets")

    assert "rtr_triage__urgent as (" in sql
    assert "rtr_triage__stale as (" in sql
    assert "from rtr_triage__urgent" in sql


def test_unread_group_gets_no_cte_but_still_keeps_its_rows_from_the_default(repository):
    # Cut every connector out of the STALE group.
    mapping = repository.mappings[0]
    mapping.connectors = [
        c
        for c in mapping.connectors
        if c.from_port not in ("REF3", "SUBJECT3") and c.to_instance != "STALE_TICKETS"
    ]

    assert "rtr_triage__stale" not in sql_for(repository, "other_tickets")
    assert ids(run(repository, "other_tickets")) == ["T4", "T5", "T6"]


def test_condition_that_cannot_be_translated_says_which_group(repository):
    router_group(repository, "STALE").expression = "SOUNDEX(AGE)"

    assert reason_for(repository, "urgent_tickets") == (
        "RTR_TRIAGE: group STALE: unsupported function SOUNDEX"
    )


def test_router_output_whose_input_is_not_connected_is_unsupported(repository):
    port(repository, "RTR_TRIAGE", "SUBJECT1").ref_field = "NOWHERE"

    assert "port NOWHERE is not connected" in reason_for(repository, "urgent_tickets")


def test_step_named_like_a_router_group_is_unsupported_not_overwritten(repository):
    # Rename the Sorter so that its CTE would have the same name as a group's CTE.
    mapping = repository.mappings[0]
    new_name = "RTR_TRIAGE__URGENT"
    mapping.instances[new_name] = mapping.instances.pop("SRT_WORK")
    mapping.instances[new_name].name = new_name
    for c in mapping.connectors:
        c.from_instance = c.from_instance.replace("SRT_WORK", new_name)
        c.to_instance = c.to_instance.replace("SRT_WORK", new_name)

    assert "two steps would both become the CTE rtr_triage__urgent" in reason_for(
        repository, "worklist"
    )


# Union


def test_union_stacks_every_input_and_keeps_duplicates(repository):
    # T1 arrives from both router groups. Only the calls have a caller.
    assert run(repository, "worklist") == [
        ("C1", "printer", "Ann"),
        ("T1", "fire", None),
        ("T1", "fire", None),
        ("T2", "login", None),
        ("T3", "typo", None),
        ("T7", "dusty", None),
    ]


def test_union_matches_columns_by_field_dependency_not_by_name_or_connector_order(repository):
    # Swap what feeds ITEM and TITLE for the phone calls; the SQL must follow.
    dependencies = transformation(repository, "UN_WORK").field_dependencies
    dependencies[dependencies.index(("ITEM2", "ITEM"))] = ("TITLE2", "ITEM")
    dependencies[dependencies.index(("TITLE2", "TITLE"))] = ("ITEM2", "TITLE")

    assert ("printer", "C1", "Ann") in run(repository, "worklist")


def test_union_group_with_nothing_connected_brings_no_rows(repository):
    mapping = repository.mappings[0]
    mapping.connectors = [c for c in mapping.connectors if c.from_instance != "SQ_CALLS"]

    assert ids(run(repository, "worklist")) == ["T1", "T1", "T2", "T3", "T7"]


def test_union_without_a_field_dependency_is_unsupported(repository):
    transformation(repository, "UN_WORK").field_dependencies.remove(("TITLE2", "TITLE"))

    assert reason_for(repository, "worklist") == (
        "UN_WORK: group PHONE has 0 input ports for TITLE, expected 1"
    )


def test_sorter_after_a_union_still_has_its_key(repository):
    # ITEM is the sort key. Stop the target reading it: the Sorter must keep it anyway.
    mapping = repository.mappings[0]
    mapping.connectors = [
        c for c in mapping.connectors if (c.to_instance, c.to_port) != ("WORKLIST", "ITEM")
    ]

    sorter_cte = sql_for(repository, "worklist").split("srt_work as (")[1].split(")")[0]
    assert "item" in sorter_cte


def test_other_custom_transformations_stay_unsupported(repository):
    transformation(repository, "UN_WORK").template = "Java Transformation"

    assert reason_for(repository, "worklist") == (
        "unsupported transformation type: Custom Transformation (Java Transformation)"
    )


@pytest.mark.parametrize(
    "name, setting, value, target",
    [
        ("RTR_TRIAGE", "Some New Option", "YES", "urgent_tickets"),
        ("UN_WORK", "Some New Option", "YES", "worklist"),
        ("UN_WORK", "Transformation Scope", "All Input", "worklist"),
        ("UN_WORK", "Generate Transaction", "YES", "worklist"),
    ],
)
def test_unsupported_setting_is_reported(repository, name, setting, value, target):
    transformation(repository, name).attributes[setting] = value

    assert value in reason_for(repository, target)
