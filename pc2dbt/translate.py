"""Translate one PowerCenter instance into SQL.

Each transformation instance becomes one CTE (ADR 0002). A CTE's columns are
named after the transformation's ports, so the next step can select them by
following the connectors.
"""

import re

# Words DuckDB will not accept as a bare column or table name.
# From: select keyword_name from duckdb_keywords() where keyword_category = 'reserved'
RESERVED_WORDS = set(
    """all analyse analyze and any array as asc asymmetric both case cast check
    collate column constraint create default deferrable desc describe distinct do
    else end except false fetch for foreign from group having in initially
    intersect into lambda lateral leading limit not null offset on only or order
    pivot placing primary qualify references returning select show some summarize
    symmetric table then to trailing true union unique unpivot using variadic when
    where window with""".split()
)

# Source Qualifier settings that change which rows come out and that we do not translate.
UNSUPPORTED_QUALIFIER_SETTINGS = ["Sql Query", "User Defined Join", "Source Filter"]


class Unsupported(Exception):
    """Something we cannot convert faithfully. The message says what."""


def sql_name(name):
    """A PowerCenter name as a SQL identifier: lower case, quoted only if needed."""
    lowered = name.lower()
    if re.fullmatch(r"[a-z_][a-z0-9_]*", lowered) and lowered not in RESERVED_WORDS:
        return lowered
    return f'"{lowered}"'


def column(expression, alias):
    """One line of a select list. Leaves out `as` when the name does not change."""
    if expression == sql_name(alias):
        return expression
    return f"{expression} as {sql_name(alias)}"


def select(columns, from_clause, distinct=False):
    """Put a select statement together, one column per line."""
    keyword = "select distinct" if distinct else "select"
    column_lines = ",\n".join(f"    {c}" for c in columns)
    return f"{keyword}\n{column_lines}\nfrom {from_clause}"


def source_qualifier(mapping, instance, relation_for):
    """A Source Qualifier reads one table.

    `relation_for` turns a source definition name into the `ref()` or `source()`
    call to select from.
    """
    transformation = mapping.transformations[instance.definition]
    for setting in UNSUPPORTED_QUALIFIER_SETTINGS:
        if transformation.attributes.get(setting, "").strip():
            raise Unsupported(f"{instance.name}: Source Qualifier setting '{setting}'")
    if len(instance.associated_sources) != 1:
        raise Unsupported(f"{instance.name}: Source Qualifier that reads more than one source")
    source_instance = mapping.instances[instance.associated_sources[0]]

    # Which source column feeds each of our ports.
    feeds = {c.to_port: c.from_port for c in mapping.incoming(instance.name)}
    # Like PowerCenter, only read the ports that something downstream uses.
    used = {c.from_port for c in mapping.outgoing(instance.name)}

    columns = []
    for port in transformation.ports:
        if port.name not in used:
            continue
        if port.name not in feeds:
            raise Unsupported(f"{instance.name}: port {port.name} has no source column")
        columns.append(column(sql_name(feeds[port.name]), port.name))

    distinct = transformation.attributes.get("Select Distinct") == "YES"
    return select(columns, relation_for(source_instance.definition), distinct)


def target(mapping, instance, definition):
    """The final select of a model: the target table's columns, in its order."""
    incoming = mapping.incoming(instance.name)
    upstream = {c.from_instance for c in incoming}
    if len(upstream) != 1:
        raise Unsupported(f"{instance.name}: target fed by {len(upstream)} instances, expected 1")
    feeds = {c.to_port: c.from_port for c in incoming}

    columns = []
    for target_column in definition.columns:
        if target_column.name in feeds:
            expression = sql_name(feeds[target_column.name])
        else:
            expression = "null"  # PowerCenter loads NULL into an unconnected column
        columns.append(column(expression, target_column.name))
    return select(columns, sql_name(upstream.pop()))


# Transformation type -> function(mapping, instance, relation_for) returning the CTE's SQL.
TRANSLATORS = {
    "Source Qualifier": source_qualifier,
}
