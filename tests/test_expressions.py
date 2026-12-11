import re
from datetime import datetime
from pathlib import Path

import duckdb
import pytest

from pc2dbt.expressions import Node, Unsupported, parse, references, substitute, to_sql
from pc2dbt.parse import MappingVariable, parse_file
from pc2dbt.translate import sql_name

ROOT = Path(__file__).resolve().parent.parent

RUN_DATE = {"$$RUN_DATE": MappingVariable("$$RUN_DATE", "date/time", "12/31/2025 00:00:00")}

# PowerCenter datatype -> DuckDB column type, for building test tables.
DUCKDB_TYPES = {
    "string": "text",
    "date/time": "timestamp",
    "integer": "integer",
    "double": "double",
    "decimal": "double",
}


def translate(text, types=None, variables=None):
    """Translate an expression whose columns keep their own names, in lower case."""
    tree = parse(text)
    columns = {name: name.lower() for name in references(tree)}
    return to_sql(tree, columns, types, variables)


def render_vars(sql):
    """Do what dbt does with var() when no value is given: use the default."""
    return re.sub(r"\{\{ var\('\w+', '?(.*?)'?\) \}\}", r"\1", sql)


def run(text, variables=None, **row):
    """Evaluate an expression in DuckDB for one row. Keyword arguments are the columns."""
    python_types = {str: "string", int: "integer", float: "double", datetime: "date/time"}
    types = {name: python_types.get(type(value), "string") for name, value in row.items()}
    sql = render_vars(translate(text, types, variables))
    db = duckdb.connect()
    if not row:
        return db.execute(f"select {sql}").fetchone()[0]
    columns = ", ".join(f"{name} {DUCKDB_TYPES[types[name]]}" for name in row)
    db.execute(f"create table t ({columns})")
    db.execute(f"insert into t values ({', '.join('?' for _ in row)})", list(row.values()))
    return db.execute(f"select {sql} from t").fetchone()[0]


def test_parse_builds_a_tree():
    assert parse("A + 2 * B") == Node(
        "binary",
        "+",
        (Node("name", "A"), Node("binary", "*", (Node("number", "2"), Node("name", "B")))),
    )


def test_nested_functions():
    text = "IIF( UPPER(LTRIM(RTRIM(TYPE))) = 'JAFFLE', 1, 0 )"

    assert translate(text) == "case when upper(ltrim(rtrim(type))) = 'JAFFLE' then 1 else 0 end"
    assert run(text, type="  jaffle ") == 1
    assert run(text, type="beverage") == 0
    assert run(text, type=None) == 0  # a NULL condition takes the "else" branch


def test_nested_iif_over_several_lines():
    text = "IIF(RATE >= 0.15,'EMEA',\r\nIIF(RATE >= 0.09,'APAC','AMER'))"

    assert [run(text, rate=r) for r in (0.2, 0.1, 0.05)] == ["EMEA", "APAC", "AMER"]


def test_strings_may_contain_commas_parentheses_and_double_quotes():
    text = """IIF(A = 'x, (y) "z" -- no', 'yes, really', 'no')"""

    assert run(text, a='x, (y) "z" -- no') == "yes, really"


def test_comments_are_ignored():
    assert run("1 + -- one\r\n 2 // two") == 3


def test_functions_and_keywords_are_not_case_sensitive():
    assert run("iif(isnull(a) or not b > 1, 'x', 'y')", a="", b=5) == "y"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2 + 3 * 4", 14),
        ("(2 + 3) * 4", 20),
        ("10 - 4 - 3", 3),
        ("10 - (4 - 3)", 9),
        ("100 / 10 / 2", 5),
        ("7 % 4 + 1", 4),
        ("-(2 + 3) * 2", -10),
        ("- -2", 2),  # must not print as --2, which SQL reads as a comment
        ("1 = 1 OR 1 = 2 AND 1 = 3", True),  # AND before OR
        ("(1 = 1 OR 1 = 2) AND 1 = 3", False),
        ("NOT 1 = 2 AND 1 = 1", False),  # (NOT 1) = 2, and 0 is not 2
        ("NOT (1 = 2) AND 1 = 1", True),
        ("NOT (1 = 2 OR 1 = 1)", False),
        ("0 = 2 < 1", True),  # PowerCenter does < before =, so this is 0 = (2 < 1)
        ("1 != 2", True),
        ("1 ^= 1", False),
    ],
)
def test_operator_precedence(text, expected):
    assert run(text) == expected


def test_not_binds_tighter_than_comparison_as_in_powercenter():
    # PowerCenter reads NOT A = 0 as (NOT A) = 0. SQL alone would read not (a = 0).
    assert translate("NOT A = 0") == "(not a) = 0"


def test_parentheses_only_where_needed():
    assert translate("(A*100)+(B*10)+C") == "a * 100 + b * 10 + c"
    assert translate("NOT ISNULL(A)") == "not (a is null)"


def test_isnull():
    assert run("ISNULL(A)", a=None) is True
    assert run("ISNULL(A)", a="") is False
    assert run("IIF(ISNULL(A), 'Unknown', A)", a=None) == "Unknown"


def test_iif_with_two_arguments_defaults_by_type():
    assert run("IIF(A > 1, 5)", a=0) == 0
    assert run("IIF(A > 1, 'big')", a=0) == ""
    assert run("IIF(A > 1, TO_DATE('2025-01-01', 'YYYY-MM-DD'))", a=0) is None


def test_iif_with_two_arguments_of_unknown_type_is_unsupported():
    with pytest.raises(Unsupported, match="unknown type"):
        translate("IIF(A > 1, B)")


def test_trunc_on_a_date_drops_the_time():
    assert run("TRUNC(D)", d=datetime(2025, 3, 4, 17, 30)) == datetime(2025, 3, 4)


def test_trunc_on_a_number_drops_the_decimals():
    assert run("TRUNC(N)", n=-2.7) == -2


def test_trunc_of_unknown_type_is_unsupported():
    with pytest.raises(Unsupported, match="TRUNC"):
        translate("TRUNC(A)")


def test_to_char_and_to_date_formats():
    moment = datetime(2025, 3, 4, 17, 30, 9)

    assert run("TO_CHAR(D, 'DD-MM-YY')", d=moment) == "04-03-25"
    assert run("TO_CHAR(D, 'yyyy/mm/dd hh24:mi:ss')", d=moment) == "2025/03/04 17:30:09"
    assert run("TO_DATE(TO_CHAR(D, 'DD-MM-YY'), 'DD-MM-YY')", d=moment) == datetime(2025, 3, 4)


@pytest.mark.parametrize("format_string", ["DD-MON-YY", "J", "YYY", "HH:MI", 'DD"T"MM'])
def test_unknown_date_format_is_unsupported(format_string):
    with pytest.raises(Unsupported, match="date format"):
        translate(f"TO_CHAR(D, '{format_string}')")


def test_date_diff_is_first_minus_second_and_keeps_fractions():
    later, earlier = datetime(2025, 1, 3, 12), datetime(2025, 1, 1)

    assert run("DATE_DIFF(A, B, 'DD')", a=later, b=earlier) == 2.5
    assert run("DATE_DIFF(B, A, 'DD')", a=later, b=earlier) == -2.5
    assert run("DATE_DIFF(A, B, 'HH')", a=later, b=earlier) == 60
    assert run("DATE_DIFF(A, TO_DATE(B, 'YYYY'), 'DD')", a=later, b=None) is None


def test_date_diff_in_months_is_unsupported():
    with pytest.raises(Unsupported, match="DATE_DIFF unit MM"):
        translate("DATE_DIFF(A, B, 'MM')")


def test_aggregates():
    db = duckdb.connect()
    db.execute("create table t (a integer)")
    db.execute("insert into t values (1), (5), (null)")
    texts = ["SUM(A)", "COUNT(A)", "COUNT(*)", "MIN(A)", "MAX(A)", "SUM(IIF(A > 1, 1, 0))"]
    select = ", ".join(translate(text) for text in texts)

    assert db.execute(f"select {select} from t").fetchone() == (6, 2, 3, 1, 5, 1)


def test_mapping_variable_becomes_dbt_var_with_the_default():
    sql = translate("$$RUN_DATE", variables=RUN_DATE)

    assert sql == "cast('{{ var('run_date', '2025-12-31') }}' as timestamp)"


def test_expression_with_mapping_variable_runs():
    text = "DATE_DIFF(TRUNC($$RUN_DATE), TRUNC(LAST_AT), 'DD')"

    assert run(text, variables=RUN_DATE, last_at=datetime(2025, 12, 1, 23, 59)) == 30


@pytest.mark.parametrize(
    "datatype, default, expected",
    [("integer", "-5", 5), ("string", "EU", "EU")],
)
def test_number_and_string_variables(datatype, default, expected):
    variables = {"$$V": MappingVariable("$$V", datatype, default)}
    text = "-$$V" if datatype == "integer" else "$$V"

    assert run(text, variables=variables) == expected


def test_undefined_variable_is_unsupported():
    with pytest.raises(Unsupported, match=r"\$\$OTHER is not defined"):
        translate("$$OTHER", variables=RUN_DATE)


def test_unknown_function_is_unsupported():
    with pytest.raises(Unsupported, match="unsupported function DECODE"):
        parse("IIF(A = 1, DECODE(B, 'x', 1), 0)")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "A +",
        "(A",
        "A B",
        "A || B",  # operator we do not translate
        ":LKP.LKP_X(A)",
        "$$$SessStartTime",
        "'it''s'",  # not a PowerCenter string
        "UPPER(A, B)",
        "SUM(A, B > 1)",  # the filtered form of SUM
        "SUM(*)",
        "'{{ boom }}'",
    ],
)
def test_anything_else_is_unsupported(text):
    with pytest.raises(Unsupported):
        translate(text)


def test_references_lists_each_name_once_without_variables_or_functions():
    tree = parse("IIF(ISNULL(a), $$RUN_DATE, MAX(B) + A + 'C' + NULL)")

    assert references(tree) == ["a", "B"]


def test_columns_are_written_as_the_caller_says_ignoring_case():
    assert to_sql(parse("price_in / 100"), {"PRICE_IN": 'sq."order"'}) == 'sq."order" / 100'


def test_name_without_a_column_is_unsupported():
    with pytest.raises(Unsupported, match="unknown name B"):
        to_sql(parse("A + B"), {"A": "a"})


def test_substitute_keeps_precedence():
    tree = substitute(parse("PRICE * v_RATE"), {"V_RATE": parse("1 + TAX")})

    assert references(tree) == ["PRICE", "TAX"]
    assert to_sql(tree, {"PRICE": "price", "TAX": "tax"}) == "price * (1 + tax)"


def test_substitute_chain_of_variables():
    # How variable ports will be inlined: in port order, each using the ones above.
    inlined = {"v_COST": parse("IIF(ISNULL(COST), 0, COST)")}
    inlined["v_PROFIT"] = substitute(parse("PRICE - v_COST"), inlined)
    tree = substitute(parse("v_PROFIT / PRICE"), inlined)

    sql = to_sql(tree, {"PRICE": "price", "COST": "cost"})

    assert sql == "(price - case when cost is null then 0 else cost end) / price"


def real_expressions():
    """Every expression in the sample export, with the transformation it belongs to."""
    repository = parse_file(ROOT / "FLOWLINE_DEMO_JAFFLESHOP.xml")
    for mapping in repository.mappings:
        for transformation in mapping.transformations.values():
            texts = [p.expression for p in transformation.ports]
            texts += [g.expression for g in transformation.groups]
            texts.append(transformation.attributes.get("Filter Condition", ""))
            texts.append(transformation.attributes.get("Join Condition", ""))
            for text in texts:
                if text.strip():
                    yield mapping, transformation, text


def test_every_expression_in_the_real_export_translates_and_runs():
    db = duckdb.connect()
    count = 0
    for mapping, transformation, text in real_expressions():
        ports = transformation.ports
        sql = to_sql(
            parse(text),
            columns={p.name: sql_name(p.name) for p in ports},
            types={p.name: p.datatype for p in ports},
            variables={v.name: v for v in mapping.variables},
        )
        # Run it against an empty table that has the transformation's ports as columns.
        columns = ", ".join(f"{sql_name(p.name)} {DUCKDB_TYPES[p.datatype]}" for p in ports)
        db.execute(f"create or replace table t ({columns})")
        db.execute(f"select {render_vars(sql)} from t")
        count += 1

    assert count > 100
