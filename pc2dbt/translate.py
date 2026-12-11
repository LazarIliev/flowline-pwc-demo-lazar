"""Translate one PowerCenter instance into SQL.

Each transformation instance becomes one CTE (ADR 0002). A Router becomes one
per output group, and an Expression with stateful variable ports needs helper
CTEs before its own. A CTE's columns are named after the transformation's ports, so
the next step can select them by following the connectors.
"""

import re
from contextlib import contextmanager

from pc2dbt.expressions import KINDS, Node, Unsupported, parse, substitute, to_sql
from pc2dbt.variables import analyse_variables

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

# For the other transformation types, every setting must be listed here, so that
# nothing is silently ignored. A setting maps to the values we accept, or to ANY
# if it cannot change which rows or values come out.
ANY = None
EXPRESSION_SETTINGS = {}
FILTER_SETTINGS = {"Filter Condition": ANY}
AGGREGATOR_SETTINGS = {
    "Aggregator Data Cache Size": ANY,
    "Aggregator Index Cache Size": ANY,
    "Cache Directory": ANY,
    "Sorted Input": ANY,  # a speed hint
    "Transformation Scope": ["All Input"],
}
SORTER_SETTINGS = {
    "Distinct": ["YES", "NO"],
    "Case Sensitive": ANY,  # only changes the row order (and Distinct, checked below)
    "Null Treated Low": ANY,  # only changes the row order
    "Merge Only": ["NO"],
    "Partitioning": ANY,
    "Sorter Cache Size": ANY,
    "Work Directory": ANY,
    "Transformation Scope": ["All Input"],
}
JOINER_SETTINGS = {
    "Join Condition": ANY,
    "Join Type": ANY,  # checked against JOIN_KEYWORDS
    "Case Sensitive String Comparison": ["YES"],
    "Joiner Data Cache Size": ANY,
    "Joiner Index Cache Size": ANY,
    "Cache Directory": ANY,
    "Sorted Input": ANY,  # a speed hint, and the next three only matter with it
    "Master Sort Order": ANY,
    "Null ordering in master": ANY,
    "Null ordering in detail": ANY,
    "Transformation Scope": ["All Input"],
}

ROUTER_SETTINGS = {}  # a Router's group conditions are on the groups, not settings
UNION_SETTINGS = {
    # These say which code runs the Union and how it may be parallelised.
    "Language": ANY,
    "Module Identifier": ANY,
    "Class Name": ANY,
    "Function Identifier": ANY,
    "Runtime Location": ANY,
    "Is Partitionable": ANY,
    "Inputs Must Block": ANY,
    "Is Active": ANY,
    "Output Is Repeatable": ANY,
    "Output Is Deterministic": ANY,
    "Requires Single Thread Per Partition": ANY,
    "Preserves Data Set Boundary": ANY,
    # These describe behaviour; we only know what a plain Union does.
    "Update Strategy Transformation": ["NO"],
    "Generate Transaction": ["NO"],
    "Transformation Scope": ["Row"],
}

# The Joiner's join type, written as: detail <keyword> master.
# "Master Outer" keeps every DETAIL row; "Detail Outer" keeps every master row.
JOIN_KEYWORDS = {
    "Normal Join": "inner join",
    "Master Outer Join": "left join",
    "Detail Outer Join": "right join",
    "Full Outer Join": "full join",
}

AGGREGATE_FUNCTIONS = {"SUM", "COUNT", "MIN", "MAX"}

# A column added to number the rows in sort order, for stateful variable ports.
ROW_NUMBER = "pc_row_number"

# What a variable port holds before the first row, by kind of datatype. From the
# PowerCenter Transformation Guide, "Variable Initialization": it is never NULL.
INITIAL_VALUES = {"number": "0", "string": "''", "date": "timestamp '0001-01-01'"}


def sql_name(name):
    """A PowerCenter name as a SQL identifier: lower case, quoted only if needed."""
    lowered = name.lower()
    if re.fullmatch(r"[a-z_][a-z0-9_]*", lowered) and lowered not in RESERVED_WORDS:
        return lowered
    return f'"{lowered}"'


def column(expression, alias):
    """One line of a select list. Leaves out `as` when the name does not change."""
    name = sql_name(alias)
    if expression in (name, f"detail.{name}", f"master.{name}"):
        return expression
    return f"{expression} as {name}"


def select(columns, from_clause, distinct=False):
    """Put a select statement together, one column per line."""
    keyword = "select distinct" if distinct else "select"
    column_lines = ",\n".join(f"    {c}" for c in columns)
    return f"{keyword}\n{column_lines}\nfrom {from_clause}"


@contextmanager
def reported_at(place):
    """Say where it happened in any Unsupported raised inside this block."""
    try:
        yield
    except Unsupported as problem:
        raise Unsupported(f"{place}: {problem}") from None


def read_transformation(mapping, instance, allowed_settings):
    """Look up an instance's transformation, refusing any option we do not translate.

    Returns (transformation, settings).
    """
    transformation = mapping.transformations[instance.definition]
    settings = {**transformation.attributes, **instance.attributes}
    for name, value in settings.items():
        if name == "Tracing Level":  # how much PowerCenter writes to its log
            continue
        accepted = allowed_settings.get(name, [])
        if accepted is not ANY and value not in accepted:
            raise Unsupported(f"{instance.name}: setting '{name}' = '{value}'")

    # A default value on an input port replaces NULLs (or, with ERROR, drops the
    # row), which we do not translate. On an output port it is only used when a
    # calculation fails, so it does not matter here.
    for port in transformation.ports:
        if "INPUT" not in port.port_type:
            continue
        harmless = ["", "NULL"]
        if "OUTPUT" in port.port_type:
            harmless.append("ERROR('TRANSFORMATION ERROR')")  # what the Designer fills in
        if port.default_value.upper() not in harmless:
            raise Unsupported(
                f"{instance.name}: port {port.name} has default value {port.default_value}"
            )
    return transformation, settings


def type_name(mapping, instance):
    """The transformation type, plus which kind it is for a Custom Transformation."""
    template = mapping.transformations[instance.definition].template
    return f"{instance.type} ({template})" if template else instance.type


def cte_name(mapping, instance_name, port_name):
    """The CTE that holds an instance's port. A Router has one CTE per output group."""
    instance = mapping.instances[instance_name]
    if instance.type != "Router":
        return sql_name(instance_name)
    ports = mapping.transformations[instance.definition].ports
    group = next(p.group for p in ports if p.name == port_name)
    return sql_name(f"{instance_name}__{group}")


def single_input(mapping, instance):
    """For a transformation with one input.

    Returns (name of the CTE to select from, {our port: the column that feeds it}).
    The connectors are what rename a column between two transformations.
    """
    incoming = mapping.incoming(instance.name)
    upstream = {cte_name(mapping, c.from_instance, c.from_port) for c in incoming}
    if len(upstream) != 1:
        raise Unsupported(f"{instance.name}: fed by {len(upstream)} instances, expected 1")
    feeds = {c.to_port: sql_name(c.from_port) for c in incoming}
    return upstream.pop(), feeds


def used_ports(mapping, instance):
    """The ports that something downstream reads, in the transformation's order."""
    used = {c.from_port for c in mapping.outgoing(instance.name)}
    return [p for p in mapping.transformations[instance.definition].ports if p.name in used]


def passed_through(instance, port, feeds):
    """A select-list line for a port that only hands its input on."""
    if port.name not in feeds:
        raise Unsupported(f"{instance.name}: port {port.name} is not connected")
    return column(feeds[port.name], port.name)


def expression_sql(mapping, transformation, tree, columns):
    """Print an expression tree as SQL. `columns` says which column each port name means."""
    types = {p.name: p.datatype for p in transformation.ports}
    variables = {v.name: v for v in mapping.variables}  # the mapping's $$ variables
    return to_sql(tree, columns, types, variables)


def port_tree(port):
    """The expression behind a port. An input/output port just repeats its input."""
    if "INPUT" in port.port_type:
        if port.expression not in ("", port.name):
            raise Unsupported(f"input port with an expression: {port.expression}")
        return Node("name", port.name)
    return parse(port.expression)


def has_aggregate(tree):
    """Does the expression call SUM, COUNT, MIN or MAX anywhere?"""
    if tree.kind == "call" and tree.value in AGGREGATE_FUNCTIONS:
        return True
    return any(has_aggregate(child) for child in tree.args)


def check_aggregate(tree, group_names, inside_aggregate=False):
    """Every column an Aggregator output reads must be grouped by or inside SUM, MAX, etc.

    PowerCenter would otherwise take the value from the last row of the group,
    which SQL cannot reproduce without knowing the row order.
    """
    if tree.kind == "call" and tree.value in AGGREGATE_FUNCTIONS:
        if inside_aggregate:
            raise Unsupported("an aggregate function inside another one")
        inside_aggregate = True
    elif tree.kind == "name" and not inside_aggregate and tree.value.upper() not in group_names:
        raise Unsupported(
            f"{tree.value} is neither grouped by nor aggregated "
            "(PowerCenter would return the last row's value)"
        )
    for child in tree.args:
        check_aggregate(child, group_names, inside_aggregate)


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


def expression(mapping, instance, relation_for):
    """An Expression computes new columns, one row in, one row out.

    With stateful variable ports it returns several CTEs, as {name: SQL}.
    """
    transformation, _ = read_transformation(mapping, instance, EXPRESSION_SETTINGS)
    upstream, feeds = single_input(mapping, instance)
    with reported_at(instance.name):
        variables = analyse_variables(transformation.ports)

    earlier_ctes = {}
    if variables.previous_row or variables.counters:
        earlier_ctes, upstream, new_columns = stateful_ctes(
            mapping, instance, variables, upstream, feeds
        )
        feeds = {**feeds, **new_columns}

    columns = []
    for port in used_ports(mapping, instance):
        with reported_at(f"{instance.name}.{port.name}"):
            # Replace each variable name with the variable's formula.
            tree = substitute(port_tree(port), variables.formulas)
            if has_aggregate(tree):
                raise Unsupported("aggregate function in an Expression transformation")
            sql = expression_sql(mapping, transformation, tree, feeds)
        columns.append(column(sql, port.name))

    final = select(columns, upstream)
    if earlier_ctes:
        return {**earlier_ctes, sql_name(instance.name): final}
    return final


def stateful_ctes(mapping, instance, variables, upstream, feeds):
    """The CTEs that must come before an Expression with stateful variable ports.

    1. __ordered: number the rows in the order the Sorter gives them.
    2. __previous_row: fetch values from the row before, with lag().
    3. __restarts: for each counter, number the runs between restarts. The
       condition being false or NULL starts a new run, and the counter is then
       the row's position within its run.

    Steps 2 and 3 only appear if needed. They are separate because SQL cannot
    put one window function inside another.

    Returns (CTEs, name of the last one, {new column name: SQL to read it}).
    """
    transformation = mapping.transformations[instance.definition]
    with reported_at(instance.name):
        order = order_by(mapping, instance)

    ordered = sql_name(f"{instance.name}__ordered")
    numbering = f"row_number() over (order by {order}) as {ROW_NUMBER}"
    ctes = {ordered: select(["*", numbering], upstream)}
    last = ordered
    new_columns = {}

    if variables.previous_row:
        columns = ["*"]
        for name, (tree, datatype) in variables.previous_row.items():
            kind = KINDS.get(datatype)
            if kind not in INITIAL_VALUES:
                raise Unsupported(f"{instance.name}: variable port of type {datatype}")
            with reported_at(instance.name):
                value = expression_sql(mapping, transformation, tree, feeds)
            # The third argument of lag() is used on the first row only.
            lag = f"lag({value}, 1, {INITIAL_VALUES[kind]}) over (order by {ROW_NUMBER})"
            columns.append(column(lag, name))
            new_columns[name] = sql_name(name)
        previous = sql_name(f"{instance.name}__previous_row")
        ctes[previous] = select(columns, last)
        last = previous

    if variables.counters:
        columns = ["*"]
        for name, tree in variables.counters.items():
            with reported_at(instance.name):
                condition = expression_sql(mapping, transformation, tree, {**feeds, **new_columns})
            run = sql_name(name.removesuffix("__COUNT") + "__RUN")
            restarts = f"sum(case when {condition} then 0 else 1 end) over (order by {ROW_NUMBER})"
            columns.append(f"{restarts} as {run}")
            # A counter starts at 0, so the first row gets 1 whether or not the
            # condition holds: the same as its position in the first run.
            new_columns[name] = f"row_number() over (partition by {run} order by {ROW_NUMBER})"
        restarts_cte = sql_name(f"{instance.name}__restarts")
        ctes[restarts_cte] = select(columns, last)
        last = restarts_cte

    return ctes, last, new_columns


def filter_rows(mapping, instance, relation_for):
    """A Filter keeps the rows that meet its condition."""
    transformation, settings = read_transformation(mapping, instance, FILTER_SETTINGS)
    upstream, feeds = single_input(mapping, instance)
    with reported_at(f"{instance.name}: filter condition"):
        tree = parse(settings.get("Filter Condition", ""))
        if has_aggregate(tree):
            raise Unsupported("aggregate function in a filter")
        condition = expression_sql(mapping, transformation, tree, feeds)

    columns = [passed_through(instance, p, feeds) for p in used_ports(mapping, instance)]
    return f"{select(columns, upstream)}\nwhere {condition}"


def aggregator(mapping, instance, relation_for):
    """An Aggregator returns one row per distinct value of its group-by ports."""
    transformation, _ = read_transformation(mapping, instance, AGGREGATOR_SETTINGS)
    upstream, feeds = single_input(mapping, instance)
    if any(p.port_type == "LOCAL VARIABLE" for p in transformation.ports):
        raise Unsupported(f"{instance.name}: variable port in an Aggregator")
    group_ports = [p for p in transformation.ports if p.expression_type == "GROUPBY"]
    if not group_ports:
        raise Unsupported(f"{instance.name}: Aggregator without group-by ports")
    group_names = {p.name.upper() for p in group_ports}

    columns = []
    for port in used_ports(mapping, instance):
        with reported_at(f"{instance.name}.{port.name}"):
            tree = port_tree(port)
            check_aggregate(tree, group_names)
            sql = expression_sql(mapping, transformation, tree, feeds)
        columns.append(column(sql, port.name))

    # Group by every group-by port, even one that nothing downstream reads.
    for port in group_ports:
        if port.name not in feeds:
            raise Unsupported(f"{instance.name}: port {port.name} is not connected")
    group_by = ", ".join(feeds[p.name] for p in group_ports)
    return f"{select(columns, upstream)}\ngroup by {group_by}"


def sort_keys(transformation):
    """A Sorter's keys as (port name, ASCENDING or DESCENDING), most important first.

    The Sorter's CTE does not order anything (a later step may not keep the order).
    Steps that depend on row order will use these keys instead.
    """
    return [(p.name, p.sort_direction) for p in transformation.ports if p.is_sort_key]


def copied_to(transformation, input_port):
    """The output ports that hand an input port's value on unchanged."""
    if transformation.template == "Union Transformation":
        return [o for i, o in transformation.field_dependencies if i == input_port]
    if transformation.type == "Router":
        return [p.name for p in transformation.ports if p.ref_field == input_port]
    outputs = []
    for port in transformation.ports:
        if "OUTPUT" not in port.port_type:
            continue
        # An input/output port repeats itself; an output port may just name an input.
        copies = port.name if "INPUT" in port.port_type else port.expression
        if copies.strip().upper() == input_port.upper():
            outputs.append(port.name)
    return outputs


def row_order(mapping, instance):
    """The order in which rows arrive at an instance, set by a Sorter upstream.

    Follows the connectors back to the Sorter. Expressions, Filters and Routers
    keep the order, though they may rename the columns. Anything else (a Union,
    Joiner, Aggregator or the source itself) leaves no order we can rely on.

    Returns (Sorter instance, keys), where each key is (column of the CTE that
    `instance` reads, ASCENDING or DESCENDING, datatype).
    """
    incoming = mapping.incoming(instance.name)
    names = {c.from_instance for c in incoming}
    if len(names) != 1:
        raise Unsupported(f"no known row order: {instance.name} has {len(names)} inputs")
    feeder = mapping.instances[names.pop()]

    if feeder.type == "Sorter":
        transformation = mapping.transformations[feeder.definition]
        datatypes = {p.name: p.datatype for p in transformation.ports}
        keys = [(name, way, datatypes[name]) for name, way in sort_keys(transformation)]
        if not keys:
            raise Unsupported(f"no known row order: {feeder.name} has no sort keys")
        return feeder, keys

    if feeder.type not in ("Expression", "Filter", "Router"):
        raise Unsupported(
            f"no known row order: rows come from {feeder.name} ({feeder.type}), "
            "not from a Sorter"
        )
    sorter_instance, keys = row_order(mapping, feeder)
    transformation = mapping.transformations[feeder.definition]
    # The ports of the feeder that we are connected to, and that its CTE therefore has.
    # For a Router these all belong to one group.
    available = {p.name: p for p in used_ports(mapping, feeder)}
    group = available[incoming[0].from_port].group

    renamed = []
    for name, way, datatype in keys:
        inputs = [c.to_port for c in mapping.incoming(feeder.name) if c.from_port == name]
        outputs = [
            output
            for input_port in inputs
            for output in copied_to(transformation, input_port)
            if output in available and available[output].group == group
        ]
        if not outputs:
            raise Unsupported(
                f"no known row order: sort key {name} of {sorter_instance.name} "
                f"is not passed on by {feeder.name}"
            )
        renamed.append((outputs[0], way, datatype))
    return sorter_instance, renamed


def order_by(mapping, instance):
    """The `order by` list that puts the rows in the order they reach an instance."""
    sorter_instance, keys = row_order(mapping, instance)
    transformation = mapping.transformations[sorter_instance.definition]
    settings = {**transformation.attributes, **sorter_instance.attributes}
    ignore_case = settings.get("Case Sensitive") == "NO"
    nulls_are_low = settings.get("Null Treated Low") == "YES"

    parts = []
    for name, way, datatype in keys:
        value = sql_name(name)
        if ignore_case and KINDS.get(datatype) == "string":
            value = f"upper({value})"
        ascending = way != "DESCENDING"
        # Low values come first when ascending and last when descending.
        nulls = "first" if nulls_are_low == ascending else "last"
        parts.append(f"{value} {'asc' if ascending else 'desc'} nulls {nulls}")
    return ", ".join(parts)


def sorter(mapping, instance, relation_for):
    """A Sorter passes rows through, optionally removing duplicates."""
    transformation, settings = read_transformation(mapping, instance, SORTER_SETTINGS)
    upstream, feeds = single_input(mapping, instance)
    distinct = settings.get("Distinct") == "YES"

    if distinct:
        if settings.get("Case Sensitive") == "NO":
            raise Unsupported(f"{instance.name}: Distinct that ignores upper and lower case")
        ports = transformation.ports  # duplicates are judged on every port
    else:
        # The sort key columns are kept even if unused, for the steps that need them.
        wanted = {p.name for p in used_ports(mapping, instance)}
        wanted |= {name for name, _ in sort_keys(transformation)}
        ports = [p for p in transformation.ports if p.name in wanted]

    columns = [passed_through(instance, p, feeds) for p in ports]
    return select(columns, upstream, distinct)


def joiner(mapping, instance, relation_for):
    """A Joiner combines two inputs, called master and detail."""
    transformation, settings = read_transformation(mapping, instance, JOINER_SETTINGS)
    join_type = settings.get("Join Type", "")
    if join_type not in JOIN_KEYWORDS:
        raise Unsupported(f"{instance.name}: join type '{join_type}'")

    # PORTTYPE says which side each port belongs to.
    side_of = {
        p.name.upper(): "master" if "MASTER" in p.port_type else "detail"
        for p in transformation.ports
    }
    # Follow the connectors to find the CTE on each side, and write each column
    # as side.column, because both sides may have a column with the same name.
    upstream = {"master": set(), "detail": set()}
    feeds = {}
    for connector in mapping.incoming(instance.name):
        side = side_of[connector.to_port.upper()]
        upstream[side].add(cte_name(mapping, connector.from_instance, connector.from_port))
        feeds[connector.to_port] = f"{side}.{sql_name(connector.from_port)}"
    for side, names in upstream.items():
        if len(names) != 1:
            raise Unsupported(f"{instance.name}: {side} side fed by {len(names)} instances")

    with reported_at(f"{instance.name}: join condition"):
        tree = parse(settings.get("Join Condition", ""))
        check_join_condition(tree, side_of)
        condition = expression_sql(mapping, transformation, tree, feeds)

    columns = [passed_through(instance, p, feeds) for p in used_ports(mapping, instance)]
    detail = upstream["detail"].pop()
    master = upstream["master"].pop()
    from_clause = f"{detail} as detail\n{JOIN_KEYWORDS[join_type]} {master} as master"
    return f"{select(columns, from_clause)}\n    on {condition}"


def check_join_condition(tree, side_of):
    """We accept `port = port` comparing the two sides, or several of those with AND."""
    if tree.kind == "binary" and tree.value == "AND":
        for part in tree.args:
            check_join_condition(part, side_of)
        return
    sides = {side_of.get(a.value.upper()) for a in tree.args if a.kind == "name"}
    if tree.value != "=" or sides != {"master", "detail"}:
        raise Unsupported("only `master port = detail port` comparisons are supported")


def router(mapping, instance, relation_for):
    """A Router sends each row to every group whose condition it meets.

    So a row can go to several groups. The default group gets the rows that meet
    no condition, including those where a condition is NULL.

    Returns {CTE name: SQL}, one entry per output group that something reads.
    """
    transformation, _ = read_transformation(mapping, instance, ROUTER_SETTINGS)
    upstream, feeds = single_input(mapping, instance)

    # The condition of every group, also unread ones: the default group needs them all.
    conditions = {}
    for group in transformation.groups:
        if group.group_type == "OUTPUT":
            with reported_at(f"{instance.name}: group {group.name}"):
                tree = parse(group.expression)
                if has_aggregate(tree):
                    raise Unsupported("aggregate function in a group condition")
                conditions[group.name] = expression_sql(mapping, transformation, tree, feeds)

    used = used_ports(mapping, instance)
    ctes = {}
    for group in sorted(transformation.groups, key=lambda g: g.order):
        outputs = [p for p in used if p.group == group.name]
        if not outputs:
            continue  # the input group, or an output group that nothing reads
        if group.group_type == "OUTPUT/DEFAULT":
            # `is not true` holds for both false and NULL.
            where = "\n    and ".join(f"({c}) is not true" for c in conditions.values())
        else:
            where = conditions[group.name]

        columns = []
        for port in outputs:
            # REF_FIELD names the input port that this output port copies.
            if port.ref_field not in feeds:
                raise Unsupported(f"{instance.name}: port {port.ref_field} is not connected")
            columns.append(column(feeds[port.ref_field], port.name))
        name = cte_name(mapping, instance.name, outputs[0].name)
        ctes[name] = f"{select(columns, upstream)}\nwhere {where}"
    return ctes


def union(mapping, instance, relation_for):
    """A Union stacks the rows of its input groups and keeps duplicates.

    FIELDDEPENDENCY elements say which input port fills which output port. The
    result has no row order, so any sorting done before a Union is lost.
    """
    transformation, _ = read_transformation(mapping, instance, UNION_SETTINGS)
    outputs = used_ports(mapping, instance)
    input_groups = sorted(
        (g for g in transformation.groups if g.group_type == "INPUT"), key=lambda g: g.order
    )

    selects = []
    for group in input_groups:
        inputs = {p.name for p in transformation.ports if p.group == group.name}
        incoming = [c for c in mapping.incoming(instance.name) if c.to_port in inputs]
        if not incoming:
            continue  # nothing is connected to this group, so it brings no rows
        upstream = {cte_name(mapping, c.from_instance, c.from_port) for c in incoming}
        if len(upstream) != 1:
            raise Unsupported(
                f"{instance.name}: group {group.name} fed by {len(upstream)} instances"
            )
        feeds = {c.to_port: sql_name(c.from_port) for c in incoming}

        columns = []
        for output in outputs:
            matches = [
                i for i, o in transformation.field_dependencies if o == output.name and i in inputs
            ]
            if len(matches) != 1:
                raise Unsupported(
                    f"{instance.name}: group {group.name} has {len(matches)} input ports "
                    f"for {output.name}, expected 1"
                )
            # PowerCenter passes NULL on from an input port with no connector.
            columns.append(column(feeds.get(matches[0], "null"), output.name))
        selects.append(select(columns, upstream.pop()))
    return "\nunion all\n".join(selects)


def target(mapping, instance, definition):
    """The final select of a model: the target table's columns, in its order."""
    incoming = mapping.incoming(instance.name)
    upstream = {cte_name(mapping, c.from_instance, c.from_port) for c in incoming}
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
    return select(columns, upstream.pop())


# Transformation type -> function(mapping, instance, relation_for) returning the CTE's
# SQL. A Router, and an Expression with stateful variables, return several CTEs
# as {name: SQL}.
TRANSLATORS = {
    "Source Qualifier": source_qualifier,
    "Expression": expression,
    "Filter": filter_rows,
    "Aggregator": aggregator,
    "Sorter": sorter,
    "Joiner": joiner,
    "Router": router,
    "Custom Transformation (Union Transformation)": union,
}
