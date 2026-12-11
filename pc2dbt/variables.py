"""Variable ports (ADR 0005).

PowerCenter works through an Expression transformation's variable ports top to
bottom, once per row, and a variable keeps its value until it is assigned again.
So what a reference means depends on port order:

- a variable defined above its reader already holds this row's value, so its
  formula can simply be copied into the reader ("stateless");
- a variable that reads itself, or one defined below it, sees the value left
  over from the previous row ("stateful"). Not translated yet.
"""

from pc2dbt.expressions import Unsupported, parse, references, substitute


def inline_variables(ports):
    """{variable name: its formula as a tree that mentions no variables}.

    Raises Unsupported if any variable port is stateful.
    """
    variable_ports = [p for p in ports if p.port_type == "LOCAL VARIABLE"]
    all_names = {p.name.upper() for p in variable_ports}

    inlined = {}  # upper-case name -> tree, for the variables above the current one
    for port in variable_ports:
        tree = parse(port.expression)
        for name in references(tree):
            if name.upper() in all_names and name.upper() not in inlined:
                raise Unsupported(
                    f"stateful variable port: {port.name} reads {name}, which still holds "
                    "the previous row's value"
                )
        inlined[port.name.upper()] = substitute(tree, inlined)
    return inlined
