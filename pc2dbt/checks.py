"""Conversion warnings: places where a faithful conversion looks unintended (ADR 0001).

Each check reads the parsed mapping and knows nothing about particular tables.
A warning never changes the generated SQL; it says what happens and how to
change it if that is not what was meant.
"""

import re
from dataclasses import dataclass

from pc2dbt import translate
from pc2dbt.expressions import Node, Unsupported, parse, references, substitute, to_sql
from pc2dbt.translate import sql_name
from pc2dbt.variables import counter_condition

COMPARISONS = {"=", "<>", "<", "<=", ">", ">="}


@dataclass
class ConversionWarning:
    """One thing a person should look at."""

    kind: str  # short name of the check
    mapping: str
    step: str  # the instance it is about
    what: str  # what happens
    mitigation: str  # what to do if that is not intended
    sql: str = ""  # SQL for the mitigation, if we can suggest some
    id: str = ""  # W1, W2, ... given when the report is put together


def find_warnings(repository, mapping):
    """Every warning for one mapping."""
    warnings = []
    for instance in mapping.instances.values():
        if instance.type == "Expression":
            warnings += check_variable_order(mapping, instance)
        if instance.type == "Joiner":
            warnings += check_join_direction(mapping, instance)
        warnings += check_crossed_connectors(repository, mapping, instance)
        warnings += check_pre_and_post_sql(mapping, instance)
    return warnings


def try_parse(text):
    """The expression tree, or None. (What cannot be parsed is reported as unsupported.)"""
    try:
        return parse(text)
    except Unsupported:
        return None


# Variable ports read after they were assigned


def upper_names(tree):
    """The same tree with every name in upper case, so that two trees can be compared."""
    value = tree.value.upper() if tree.kind == "name" else tree.value
    return Node(tree.kind, value, tuple(upper_names(child) for child in tree.args))


def comparisons(tree):
    """Every comparison anywhere in an expression."""
    if tree.kind == "binary" and tree.value in COMPARISONS:
        yield tree
    for child in tree.args:
        yield from comparisons(child)


def check_variable_order(mapping, instance):
    """A comparison whose two sides are the same value, because of port order.

    The usual way to compare with the previous row is to read a variable such as
    v_PREV_ID and only afterwards (lower down) set it to ID. If it is set first,
    `v_PREV_ID = ID` compares this row with itself.
    """
    ports = mapping.transformations[instance.definition].ports
    variables = [p for p in ports if p.port_type == "LOCAL VARIABLE"]
    outputs = [p for p in ports if p.port_type == "OUTPUT"]

    assigned = {}  # variables set so far -> their formula
    found = {}  # reading port name -> (port, [(variable, operator, other side)])
    for port in variables + outputs:  # the order PowerCenter evaluates them in
        tree = try_parse(port.expression)
        if tree is None:
            continue
        tree = upper_names(tree)
        for comparison in comparisons(tree):
            left, right = comparison.args
            # Different as written, but the same once the variables are filled in.
            if left != right and substitute(left, assigned) == substitute(right, assigned):
                variable, other = (left, right)
                if not (left.kind == "name" and left.value in assigned):
                    variable, other = (right, left)
                _, comparisons_here = found.setdefault(port.name, (port, []))
                comparisons_here.append((variable, comparison.value, other))
        if port in variables:
            assigned[port.name.upper()] = substitute(tree, assigned)

    return [
        _variable_order_warning(mapping, instance, port, found_here, assigned)
        for port, found_here in found.values()
    ]


def _variable_order_warning(mapping, instance, reader, found, assigned):
    names = {p.name.upper(): p.name for p in mapping.transformations[instance.definition].ports}

    def shown(tree):
        """An expression with the port names as the XML writes them."""
        try:
            return to_sql(tree, names)
        except Unsupported:  # a warning must never stop the conversion
            return "(an expression)"

    written = ", ".join(f"{shown(v)} {op} {shown(other)}" for v, op, other in found)
    really = ", ".join(
        f"{shown(substitute(v, assigned))} {op} {shown(substitute(other, assigned))}"
        for v, op, other in found
    )
    variables = ", ".join(shown(v) for v, _, _ in found)
    what = (
        f"{reader.name} tests {written}, which looks like a comparison with the previous row. "
        f"But the port list sets {variables} above {reader.name}, so this row's value is "
        f"already stored when {reader.name} reads it. The test is really {really}: it gives "
        "the same answer on every row (unless a value is NULL), so a change from one row to "
        "the next is never noticed."
    )
    mitigation = f"In PowerCenter, move {variables} below {reader.name} in the port list."
    columns = [substitute(other, assigned) for _, _, other in found]
    sql = _corrected_sql(mapping, instance, reader, columns)
    if sql:
        mitigation += " In dbt, calculate it like this instead:"
    return ConversionWarning(
        "variable port order", mapping.name, instance.name, what, mitigation, sql
    )


def _corrected_sql(mapping, instance, reader, columns):
    """The window function the author most likely meant, or "" if we cannot suggest one."""
    feeds = {c.to_port.upper(): sql_name(c.from_port) for c in mapping.incoming(instance.name)}
    compared = [feeds[r.upper()] for c in columns for r in references(c) if r.upper() in feeds]
    if not compared:  # nothing from the input rows to group by
        return ""
    try:
        _, keys = translate.row_order(mapping, instance)
        order = [sql_name(name) for name, _, _ in keys]
    except Unsupported:
        order = ["<the sort columns>"]
    partition = ", ".join(compared)
    rest = ", ".join(k for k in order if k not in compared) or ", ".join(order)
    numbering = f"row_number() over (partition by {partition} order by {rest})"

    tree = try_parse(reader.expression)
    if counter_condition(reader, tree) is not None:
        return numbering
    if tree.value == "IIF" and tree.args[1:] == (Node("number", "0"), Node("number", "1")):
        # A flag that is 1 on the first row of each group.
        return f"case when {numbering} = 1 then 1 else 0 end"
    return "\n".join(f"lag({c}) over (order by {', '.join(order)})" for c in compared)


# Join direction


def check_join_direction(mapping, instance):
    """A Master Outer Join followed by NULL handling on the side that is always kept.

    A Master Outer Join keeps every DETAIL row and drops unmatched MASTER rows.
    So detail columns are never NULL because of the join. If later logic still
    replaces NULLs in them, the author probably expected the detail side to be
    the optional one: that is, to keep the master rows.
    """
    transformation = mapping.transformations[instance.definition]
    settings = {**transformation.attributes, **instance.attributes}
    if settings.get("Join Type") != "Master Outer Join":
        return []

    ports = {p.name: p for p in transformation.ports}
    sides = {"master": set(), "detail": set()}  # the instances that feed each side
    columns = {}  # joiner port -> (side, the column that feeds it)
    for connector in mapping.incoming(instance.name):
        side = "master" if "MASTER" in ports[connector.to_port].port_type else "detail"
        sides[side].add(connector.from_instance)
        columns[connector.to_port] = (side, sql_name(connector.from_port))

    handled = {}  # detail column -> the steps that test it for NULL
    for port, (side, _) in columns.items():
        steps = null_tests(mapping, instance.name, port) if side == "detail" else set()
        if steps:
            handled[port] = steps
    if not handled:
        return []

    master = ", ".join(sorted(sides["master"]))
    detail = ", ".join(sorted(sides["detail"]))
    steps = ", ".join(sorted(set().union(*handled.values())))
    what = (
        f"This Master Outer Join keeps every row from {detail} (detail) and drops the rows "
        f"from {master} (master) that have no match. But later logic ({steps}) handles NULLs "
        f"in {', '.join(handled)}. These come from {detail}, so its author seems to have "
        f"expected {detail} to be the side that can be missing. If so, unmatched rows from "
        f"{master} are being lost."
    )
    mitigation = (
        f"If every row from {master} should be kept, change `left join` to `right join` in "
        f"CTE {sql_name(instance.name)} (in PowerCenter: swap which input is master)."
    )
    master_cte = ", ".join(sorted(sql_name(n) for n in sides["master"]))
    detail_cte = ", ".join(sorted(sql_name(n) for n in sides["detail"]))
    sql = f"from {detail_cte} as detail\nright join {master_cte} as master"

    keys = _detail_keys_passed_on(mapping, instance, settings, columns)
    if keys:
        mitigation += (
            " Also take the join key from the master side, or it will be NULL on the rows "
            "you get back: the first line below replaces that column in the select list."
        )
        sql = ",\n".join(keys) + "\n" + sql
    return [
        ConversionWarning("join direction", mapping.name, instance.name, what, mitigation, sql)
    ]


def _detail_keys_passed_on(mapping, instance, settings, columns):
    """For each join key the joiner hands on from the detail side: the master replacement."""
    tree = try_parse(settings.get("Join Condition", ""))
    if tree is None:
        return []
    passed_on = {c.from_port for c in mapping.outgoing(instance.name)}
    by_upper = {name.upper(): name for name in columns}

    replacements = []
    for comparison in comparisons(tree):
        names = [by_upper.get(a.value.upper()) for a in comparison.args if a.kind == "name"]
        sides = {columns[n][0]: n for n in names if n}
        if len(sides) == 2 and sides["detail"] in passed_on:
            master_column = columns[sides["master"]][1]
            replacements.append(f"master.{master_column} as {sql_name(sides['detail'])}")
    return replacements


def null_tests(mapping, instance_name, port_name):
    """The downstream steps that call ISNULL on a column, following it while unchanged."""
    found = set()
    for connector in mapping.outgoing(instance_name):
        receiver = mapping.instances[connector.to_instance]
        if connector.from_port != port_name or receiver.kind == "TARGET":
            continue
        transformation = mapping.transformations[receiver.definition]
        if connector.to_port.upper() in tested_for_null(transformation, receiver):
            found.add(receiver.name)
        for output in translate.copied_to(transformation, connector.to_port):
            found |= null_tests(mapping, receiver.name, output)
    return found


def tested_for_null(transformation, instance):
    """The names (upper case) that appear inside ISNULL() anywhere in a transformation."""
    settings = {**transformation.attributes, **instance.attributes}
    texts = [p.expression for p in transformation.ports]
    texts += [g.expression for g in transformation.groups]
    texts.append(settings.get("Filter Condition", ""))
    names = set()

    def visit(node):
        if node.kind == "call" and node.value == "ISNULL":
            names.update(r.upper() for r in references(node))
        for child in node.args:
            visit(child)

    for text in texts:
        tree = try_parse(text) if text else None
        if tree:
            visit(tree)
    return names


# Crossed connectors


def check_crossed_connectors(repository, mapping, instance):
    """A column wired into a differently named column, although its own name is there.

    For example SUBTOTAL -> SUBTOTAL_CENTS into a table that also has SUBTOTAL.
    Not reported:
    - a plain rename (nothing at the destination has the old name);
    - a column that goes to its own name as well, or gets that name from
      elsewhere (both sides of a join often have an ID);
    - PowerCenter's way of avoiding a clash, adding a number: ID -> ID1.
    """
    if instance.kind == "TARGET":
        inputs = {c.name.upper() for c in repository.targets[instance.definition].columns}
    elif instance.kind == "TRANSFORMATION":
        ports = mapping.transformations[instance.definition].ports
        inputs = {p.name.upper() for p in ports if "INPUT" in p.port_type}
    else:
        return []

    incoming = mapping.incoming(instance.name)
    fed_by_namesake = {
        c.to_port.upper() for c in incoming if c.from_port.upper() == c.to_port.upper()
    }
    crossed = []
    for connector in incoming:
        old, new = connector.from_port.upper(), connector.to_port.upper()
        numbered = re.fullmatch(re.escape(old) + r"\d+", new)
        if old != new and old in inputs and old not in fed_by_namesake and not numbered:
            crossed.append(connector)
    if not crossed:
        return []

    wires = ", ".join(f"{c.from_port} -> {c.to_port}" for c in crossed)
    what = (
        f"Columns are connected to a different column than the one with their name: {wires}. "
        f"So in {instance.name} these columns hold each other's values."
    )
    mitigation = (
        "If unintended, connect each column to its namesake. Check the steps that read them "
        "first: some may already compensate for the swap. In dbt, select each of these under "
        "its own name:"
    )
    sql = ",\n".join(sql_name(c.from_port) for c in crossed)
    return [
        ConversionWarning("crossed connectors", mapping.name, instance.name, what, mitigation, sql)
    ]


# Pre and post SQL


def check_pre_and_post_sql(mapping, instance):
    """SQL that PowerCenter runs before or after the load, which the model leaves out.

    Emptying the target before loading it needs no warning: dbt rebuilds the table.
    """
    settings = dict(instance.attributes)
    if instance.kind == "TRANSFORMATION":
        settings = {**mapping.transformations[instance.definition].attributes, **settings}

    warnings = []
    for name in ("Pre SQL", "Post SQL"):
        statement = settings.get(name, "").strip()
        if not statement:
            continue
        if name == "Pre SQL" and instance.kind == "TARGET":
            own_table = re.escape(instance.definition)
            pattern = rf"TRUNCATE\s+TABLE\s+(\w+\.)?{own_table}\s*;?"
            if re.fullmatch(pattern, statement, re.IGNORECASE):
                continue
        what = f"PowerCenter runs this {name} on {instance.name}. The dbt model does not."
        mitigation = (
            "If it is still needed, rewrite it for your warehouse and add it to the model as a "
            f"dbt {'pre_hook' if name == 'Pre SQL' else 'post_hook'}:"
        )
        kind = name.lower()
        warnings.append(
            ConversionWarning(kind, mapping.name, instance.name, what, mitigation, statement)
        )
    return warnings
