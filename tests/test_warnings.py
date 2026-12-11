"""Each conversion warning: when it fires, and when it must not. Then the report."""

import re
from pathlib import Path

import duckdb
import pytest

from pc2dbt.cli import main
from pc2dbt.parse import Connector, Port, parse_file
from pc2dbt.project import convert
from test_translate import port, sql_for, transformation
from test_variables import set_variables, swap_variable_ports

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gym.xml"


@pytest.fixture
def repository():
    return parse_file(FIXTURE)


def warnings(repository, model_name, kind):
    """The warnings of one kind on one model."""
    models, _ = convert(repository)
    model = next(m for m in models if m.name == model_name)
    return [w for w in model.warnings if w.kind == kind]


# Variable port order


def test_variable_order_is_fine_when_read_before_assigned(repository):
    assert warnings(repository, "visit_log", "variable port order") == []


def test_variable_assigned_before_it_is_read(repository):
    swap_variable_ports(repository)

    [warning] = warnings(repository, "visit_log", "variable port order")

    assert (warning.mapping, warning.step) == ("m_VISITS", "EXP_NUMBER")
    assert "The test is really WHO = WHO" in warning.what
    assert warning.sql == "row_number() over (partition by member1 order by visit_order1)"


def test_variable_order_warning_does_not_need_a_stateful_variable(repository):
    # A "first row of this member?" flag: no counter, so the SQL is stateless.
    set_variables(repository, "IIF(v_PREV_WHO = WHO, 0, 1)", "WHO")
    swap_variable_ports(repository)

    [warning] = warnings(repository, "visit_log", "variable port order")

    assert "pc_row_number" not in sql_for(repository, "visit_log")
    assert warning.sql == (
        "case when row_number() over (partition by member1 order by visit_order1) = 1 "
        "then 1 else 0 end"
    )


def test_comparing_a_variable_with_a_different_column_is_fine(repository):
    set_variables(repository, "IIF(v_PREV_WHO = COACH, 0, 1)", "WHO")
    swap_variable_ports(repository)

    assert warnings(repository, "visit_log", "variable port order") == []


@pytest.mark.parametrize("constant", ["'x'", "$$UNDEFINED"])
def test_comparing_a_constant_still_warns_without_inventing_sql(repository, constant):
    set_variables(repository, f"IIF(v_PREV_WHO = {constant}, 0, 1)", constant)
    swap_variable_ports(repository)

    models, skipped = convert(repository)  # must not crash

    result = next(r for r in models + skipped if r.warnings and r.mapping == "m_VISITS")
    [warning] = [w for w in result.warnings if w.kind == "variable port order"]
    assert warning.sql == ""


def run_sql(sql, db):
    return db.execute(re.sub(r"\{\{ source\('\w+', '(\w+)'\) \}\}", r"\1", sql))


def test_the_suggested_counter_gives_the_intended_numbers(repository):
    swap_variable_ports(repository)
    [warning] = warnings(repository, "visit_log", "variable port order")
    db = duckdb.connect()
    db.execute("create table visits as select 1 as member1, 1 as visit_order1")
    db.execute("insert into visits values (1, 2), (2, 3)")

    rows = db.execute(f"select {warning.sql} from visits order by visit_order1").fetchall()

    assert rows == [(1,), (2,), (1,)]


# Join direction


def payments_database():
    """Bob has paid nothing; payer 9 is not a member."""
    db = duckdb.connect()
    db.execute("create table members (member_id int, name text)")
    db.execute("insert into members values (1, 'Ann'), (2, 'Bob')")
    db.execute("create table fees (payer_id int, amount int)")
    db.execute("insert into fees values (1, 30), (9, 5)")
    return db


def test_join_that_probably_keeps_the_wrong_side(repository):
    [warning] = warnings(repository, "payments", "join direction")

    assert warning.step == "JNR_PAID"
    assert "later logic (EXP_FILL) handles NULLs in AMOUNT" in warning.what
    assert warning.sql == (
        "master.member_id as payer_id\nfrom sq_fees as detail\nright join sq_members as master"
    )


def test_join_warning_does_not_change_the_sql(repository):
    rows = run_sql(sql_for(repository, "payments"), payments_database()).fetchall()

    # Faithful: every payment is kept, and Bob is lost.
    assert sorted(rows, key=str) == [(1, "Ann", 30), (9, None, 5)]


def test_applying_the_suggested_join_fix_keeps_every_member(repository):
    sql = sql_for(repository, "payments")
    sql = sql.replace("left join sq_members", "right join sq_members")
    sql = sql.replace("detail.payer_id,", "master.member_id as payer_id,")

    rows = run_sql(sql, payments_database()).fetchall()

    assert sorted(rows) == [(1, "Ann", 30), (2, "Bob", 0)]


def test_null_handling_on_the_side_that_can_be_missing_is_fine(repository):
    # NAME comes from the master side, which really can be NULL after this join.
    port(repository, "EXP_FILL", "PAID").expression = "IIF(ISNULL(NAME), 0, AMOUNT_IN)"

    assert warnings(repository, "payments", "join direction") == []


def test_no_join_warning_without_null_handling(repository):
    port(repository, "EXP_FILL", "PAID").expression = "AMOUNT_IN"

    assert warnings(repository, "payments", "join direction") == []


@pytest.mark.parametrize("join_type", ["Normal Join", "Full Outer Join"])
def test_no_join_warning_for_other_join_types(repository, join_type):
    transformation(repository, "JNR_PAID").attributes["Join Type"] = join_type

    assert warnings(repository, "payments", "join direction") == []


# Crossed connectors


def rewire(repository, mapping_index, to_instance, to_port, from_port):
    """Feed a port from a different column of the same upstream instance."""
    connectors = repository.mappings[mapping_index].connectors
    connector = next(
        c for c in connectors if c.to_instance == to_instance and c.to_port == to_port
    )
    connector.from_port = from_port


def test_no_crossed_connectors_despite_renames(repository):
    # WHO -> MEMBER and VISIT_ORDER1 -> SEQUENCE_NO are plain renames.
    assert warnings(repository, "visit_log", "crossed connectors") == []


def test_swapped_columns_into_a_target(repository):
    rewire(repository, 0, "VISIT_LOG", "COACH", "WHO")
    rewire(repository, 0, "VISIT_LOG", "MEMBER", "COACH")

    [warning] = warnings(repository, "visit_log", "crossed connectors")

    # MEMBER has no namesake coming in (it is called WHO here), so only COACH -> MEMBER
    # is a crossing: COACH is a column of the target and gets something else.
    assert warning.step == "VISIT_LOG"
    assert "COACH -> MEMBER" in warning.what
    assert warning.sql == "coach"


def test_swap_into_a_transformation(repository):
    rewire(repository, 0, "RTR_VISITS", "MEMBER", "COACH")
    rewire(repository, 0, "RTR_VISITS", "COACH", "MEMBER")

    [warning] = warnings(repository, "visit_log", "crossed connectors")

    assert warning.step == "RTR_VISITS"
    assert "COACH -> MEMBER" in warning.what and "MEMBER -> COACH" in warning.what


def test_powercenter_number_suffix_is_not_a_crossing(repository):
    # ID and ID1: a joiner gets ID from both sides, so PowerCenter renames one.
    mapping = repository.mappings[1]
    ports = transformation(repository, "EXP_FILL").ports
    ports.append(Port("NAME1", "INPUT", "string", "", "", "", "", False, "", ""))
    mapping.connectors = [
        c for c in mapping.connectors if (c.to_instance, c.to_port) != ("EXP_FILL", "NAME")
    ]
    mapping.connectors.append(Connector("JNR_PAID", "NAME", "EXP_FILL", "NAME1"))

    assert [w for w in convert(repository)[0][1].warnings if w.kind == "crossed connectors"] == []


def test_copying_a_column_to_a_second_name_is_not_a_crossing(repository):
    rewire(repository, 0, "VISIT_LOG", "MEMBER", "COACH")  # COACH still goes to COACH

    assert warnings(repository, "visit_log", "crossed connectors") == []


# Pre and post SQL


def target_settings(repository):
    return repository.mappings[0].instances["VISIT_LOG"].attributes


def test_truncating_the_own_table_needs_no_warning(repository):
    assert warnings(repository, "visit_log", "pre sql") == []


@pytest.mark.parametrize(
    "setting, statement",
    [
        ("Pre SQL", "DELETE FROM GYM.VISIT_LOG WHERE VISIT_NO < 10"),
        ("Pre SQL", "TRUNCATE TABLE GYM.SOMETHING_ELSE"),
        ("Pre SQL", "TRUNCATE TABLE GYM.VISIT_LOG; DELETE FROM GYM.MEMBERS"),
        ("Post SQL", "TRUNCATE TABLE GYM.VISIT_LOG"),
    ],
)
def test_other_pre_and_post_sql_is_reported(repository, setting, statement):
    target_settings(repository)[setting] = statement

    [warning] = warnings(repository, "visit_log", setting.lower())

    assert warning.sql == statement


def test_jinja_in_a_warning_does_not_reach_dbt(repository):
    target_settings(repository)["Post SQL"] = "select '{{ x }}'"

    assert "{{ x }}" not in sql_for(repository, "visit_log")


# Which models a warning applies to, and the report


def test_warning_only_applies_downstream_of_the_flagged_step(repository):
    swap_variable_ports(repository)

    models = {m.name: m for m in convert(repository)[0]}

    assert [w.step for w in models["visit_log"].warnings] == ["EXP_NUMBER"]
    assert [w.step for w in models["payments"].warnings] == ["JNR_PAID"]
    # LOG_COPY reads VISIT_LOG through ref(), so it is affected too.
    assert models["log_copy"].warnings == []
    assert [(name, w.step) for name, w in models["log_copy"].inherited] == [
        ("visit_log", "EXP_NUMBER")
    ]


def test_model_with_warnings_starts_with_them_as_comments(repository):
    sql = sql_for(repository, "payments")

    assert sql.startswith("-- Generated by pc2dbt")
    assert "-- WARNING W1 (join direction) at JNR_PAID" in sql
    assert "--       right join sq_members as master" in sql


def test_report_lists_every_target_and_warnings_do_not_fail_the_run(tmp_path):
    exit_code = main([str(FIXTURE), "-o", str(tmp_path)])

    report = (tmp_path / "conversion_report.md").read_text()
    assert exit_code == 0
    assert "3 targets: 2 converted, 1 converted with warnings, 0 unsupported." in report
    assert "| m_VISITS | visit_log | converted |" in report
    assert "| m_PAYMENTS | payments | converted with warnings | W1 |" in report
    assert "### W1. Join direction: JNR_PAID" in report
    assert "right join sq_members as master" in report


def test_report_gives_the_reason_for_an_unsupported_target(tmp_path, repository):
    xml = FIXTURE.read_text(encoding="cp1252").replace("v_SEQ + 1, 1)", "v_SEQ + 2, 1)")
    changed = tmp_path / "gym.xml"
    changed.write_text(xml, encoding="cp1252")

    exit_code = main([str(changed), "-o", str(tmp_path / "out")])

    report = (tmp_path / "out" / "conversion_report.md").read_text()
    assert exit_code == 1
    assert "| m_VISITS | visit_log | unsupported |" in report
    assert "**visit_log** (m_VISITS): EXP_NUMBER: stateful variable port" in report
    assert "**log_copy** (m_COPY): upstream visit_log was skipped" in report
