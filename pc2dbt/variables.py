"""Variable ports (ADR 0005).

PowerCenter works through an Expression transformation's variable ports top to
bottom, once per row, and a variable keeps its value until it is assigned again.
So what a reference means depends on port order:

- a variable defined above its reader already holds this row's value, so its
  formula can simply be copied into the reader;
- a variable defined below its reader still holds the previous row's value. If
  it is a plain copy of an input, that is the input's value on the previous row;
- a variable of the form IIF(condition, itself + 1, 1) is a counter.

The last two are "stateful": they need the rows in a known order. Anything else
that carries a value between rows is unsupported.
"""

from dataclasses import dataclass, field

from pc2dbt.expressions import KINDS, Node, Unsupported, parse, references, substitute


@dataclass
class Variables:
    """What an Expression's variable ports mean.

    Stateful values become new columns, which the formulas refer to by name.
    All names are upper case.
    """

    formulas: dict = field(default_factory=dict)  # variable -> tree for its value on this row
    previous_row: dict = field(default_factory=dict)  # new column -> (tree, datatype)
    counters: dict = field(default_factory=dict)  # new column -> condition tree


def analyse_variables(ports):
    """Work out every variable port, in port order. Raises Unsupported."""
    variable_ports = {p.name.upper(): p for p in ports if p.port_type == "LOCAL VARIABLE"}
    inputs = {p.name.upper() for p in ports if "INPUT" in p.port_type}
    result = Variables()

    for name, port in variable_ports.items():
        tree = parse(port.expression)
        condition = counter_condition(port, tree)
        if condition is None:
            result.formulas[name] = _resolve(tree, port, variable_ports, inputs, result)
            continue
        condition = _resolve(condition, port, variable_ports, inputs, result)
        if any(r.upper() in result.counters for r in references(condition)):
            raise Unsupported(f"stateful variable port: {port.name} depends on another counter")
        column = f"{name}__COUNT"
        result.counters[column] = condition
        result.formulas[name] = Node("name", column)
    return result


def counter_condition(port, tree):
    """The condition, if the formula is IIF(condition, <this port> + 1, 1). Otherwise None."""
    if tree.kind != "call" or tree.value != "IIF" or len(tree.args) != 3:
        return None
    condition, then, otherwise = tree.args
    one = Node("number", "1")
    adds_one = (
        then.kind == "binary"
        and then.value == "+"
        and then.args[0].kind == "name"
        and then.args[0].value.upper() == port.name.upper()
        and then.args[1] == one
    )
    reads_itself = port.name.upper() in (r.upper() for r in references(condition))
    if adds_one and otherwise == one and not reads_itself and KINDS.get(port.datatype) == "number":
        return condition
    return None


def _resolve(tree, reader, variable_ports, inputs, result):
    """Rewrite a formula so that it mentions only input ports and new columns."""
    replacements = dict(result.formulas)  # the variables above the reader
    for reference in references(tree):
        name = reference.upper()
        if name == reader.name.upper():
            raise Unsupported(
                f"stateful variable port: {reader.name} reads itself, and is not a "
                f"counter of the form IIF(condition, {reader.name} + 1, 1)"
            )
        if name in variable_ports and name not in result.formulas:  # defined below
            below = variable_ports[name]
            # What that variable was set to, on the previous row.
            copied = parse(below.expression)
            value = substitute(copied, result.formulas)
            only_inputs = all(r.upper() in inputs for r in references(value))
            if copied.kind != "name" or not only_inputs:
                raise Unsupported(
                    f"stateful variable port: {reader.name} reads {below.name}, which still "
                    "holds the previous row's value and is not a plain copy of an input"
                )
            column = f"{name}__PREVIOUS"
            result.previous_row[column] = (value, below.datatype)
            replacements[name] = Node("name", column)
    return substitute(tree, replacements)
