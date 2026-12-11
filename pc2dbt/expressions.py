"""PowerCenter expression -> tree -> DuckDB SQL (ADR 0004).

    tree = parse("IIF(ISNULL(PRICE_IN), 0, PRICE_IN / 100)")
    references(tree)                              # ['PRICE_IN']
    to_sql(tree, columns={"PRICE_IN": "price"})   # 'case when price is null then ...'

Only what is listed in this file is supported. Anything else raises Unsupported.
Names are matched without regard to case, as PowerCenter does.
"""

import re
from dataclasses import dataclass
from datetime import datetime


class Unsupported(Exception):
    """Something we cannot convert faithfully. The message says what."""


@dataclass
class Node:
    """One piece of an expression tree."""

    kind: str  # number, string, constant, name, variable, star, unary, binary or call
    value: str  # the literal, name, operator or function name
    args: tuple = ()  # the child nodes of an operator or function


# Binary operators, loosest first. Operators in the same row bind equally tightly.
# From Informatica's "Operator precedence" page; unary -, + and NOT bind tighter than all.
OPERATOR_LEVELS = [
    ("OR",),
    ("AND",),
    ("=", "<>", "!=", "^="),
    ("<", "<=", ">", ">="),
    ("+", "-"),
    ("*", "/", "%"),
]

# Supported functions -> (fewest arguments, most arguments).
FUNCTIONS = {
    "IIF": (2, 3),
    "ISNULL": (1, 1),
    "UPPER": (1, 1),
    "LTRIM": (1, 2),
    "RTRIM": (1, 2),
    "TRUNC": (1, 1),
    "TO_DATE": (2, 2),
    "TO_CHAR": (2, 2),
    "DATE_DIFF": (3, 3),
    "SUM": (1, 1),
    "COUNT": (1, 1),
    "MIN": (1, 1),
    "MAX": (1, 1),
}

TOKEN = re.compile(
    r"""
    (?P<skip>     \s+ | (?:--|//)[^\r\n]* )           # spaces, line breaks, comments
  | (?P<number>   (?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)? )
  | (?P<string>   '[^']*' )                           # PowerCenter strings cannot contain '
  | (?P<variable> \$\$\w+ )
  | (?P<word>     [A-Za-z_]\w* )
  | (?P<symbol>   <= | >= | <> | != | \^= | [-+*/%=<>(),] )
    """,
    re.VERBOSE,
)


def tokenize(text):
    """Cut the text into (kind, text) pairs."""
    tokens = []
    position = 0
    while position < len(text):
        match = TOKEN.match(text, position)
        if not match:
            raise Unsupported(f"unsupported syntax in expression at: {text[position:][:20]}")
        if match.lastgroup != "skip":
            tokens.append((match.lastgroup, match.group()))
        position = match.end()
    return tokens


def parse(text):
    """Turn expression text into a tree of Nodes."""
    parser = _Parser(tokenize(text))
    tree = parser.binary(0)
    if parser.peek() is not None:
        raise Unsupported(f"unexpected '{parser.peek()}' in expression: {text}")
    return tree


class _Parser:
    """Recursive descent: one method per kind of thing, each reading the tokens it needs."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.position = 0

    def peek(self):
        """The next token in upper case, without consuming it. None at the end."""
        if self.position == len(self.tokens):
            return None
        return self.tokens[self.position][1].upper()

    def take(self):
        """Consume the next token and return (kind, text)."""
        if self.position == len(self.tokens):
            raise Unsupported("expression ends too early")
        self.position += 1
        return self.tokens[self.position - 1]

    def expect(self, symbol):
        found = self.take()[1]
        if found != symbol:
            raise Unsupported(f"expected '{symbol}' in expression, found '{found}'")

    def binary(self, level):
        """A chain such as a + b - c, using the operators of this level or tighter."""
        if level == len(OPERATOR_LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while self.peek() in OPERATOR_LEVELS[level]:
            operator = self.take()[1].upper()
            if operator in ("!=", "^="):
                operator = "<>"
            left = Node("binary", operator, (left, self.binary(level + 1)))
        return left

    def unary(self):
        if self.peek() in ("-", "+", "NOT"):
            operator = self.take()[1].upper()
            return Node("unary", operator, (self.unary(),))
        return self.primary()

    def primary(self):
        """A literal, a name, a function call or something in parentheses."""
        kind, text = self.take()
        if text == "(":
            inside = self.binary(0)
            self.expect(")")
            return inside
        if kind == "number":
            return Node("number", text)
        if kind == "string":
            return Node("string", text[1:-1])
        if kind == "variable":
            return Node("variable", text)
        if kind == "word" and text.upper() not in ("AND", "OR"):
            if self.peek() == "(":
                return self.call(text.upper())
            if text.upper() in ("NULL", "TRUE", "FALSE"):
                return Node("constant", text.upper())
            return Node("name", text)
        raise Unsupported(f"unexpected '{text}' in expression")

    def call(self, function):
        if function not in FUNCTIONS:
            raise Unsupported(f"unsupported function {function}")
        self.expect("(")
        args = []
        if function == "COUNT" and self.peek() == "*":
            self.take()
            args.append(Node("star", "*"))
        elif self.peek() != ")":
            args.append(self.binary(0))
            while self.peek() == ",":
                self.take()
                args.append(self.binary(0))
        self.expect(")")
        fewest, most = FUNCTIONS[function]
        if not fewest <= len(args) <= most:
            raise Unsupported(f"{function} with {len(args)} arguments")
        return Node("call", function, tuple(args))


def references(tree):
    """The column and port names an expression reads, each once, in order of appearance."""
    found = {}  # upper-case name -> name as first written

    def visit(node):
        if node.kind == "name":
            found.setdefault(node.value.upper(), node.value)
        for child in node.args:
            visit(child)

    visit(tree)
    return list(found.values())


def substitute(tree, replacements):
    """A copy of the tree with some names replaced by whole trees ({name: tree}).

    Used to inline variable ports. Because we replace a node of the tree, not a
    piece of text, to_sql() adds whatever parentheses are needed. Replacements
    are not searched again.
    """
    by_name = {name.upper(): node for name, node in replacements.items()}

    def visit(node):
        if node.kind == "name" and node.value.upper() in by_name:
            return by_name[node.value.upper()]
        return Node(node.kind, node.value, tuple(visit(child) for child in node.args))

    return visit(tree)


# How tightly each construct binds in SQL: a higher number binds tighter.
# (SQL differs from PowerCenter here: NOT is loose, and = and < are equal.)
SQL_LEVELS = {
    "OR": 1,
    "AND": 2,
    "=": 5, "<>": 5, "<": 5, "<=": 5, ">": 5, ">=": 5,
    "+": 6, "-": 6,
    "*": 7, "/": 7, "%": 7,
}  # fmt: skip
NOT_LEVEL = 3
IS_NULL_LEVEL = 4
SIGN_LEVEL = 8  # unary - and +
ATOM = 9  # never needs parentheses: a literal, a column, a function call

# PowerCenter date format codes -> DuckDB strptime/strftime codes.
DATE_CODES = {
    "YYYY": "%Y", "YY": "%y", "MM": "%m", "DD": "%d",
    "HH24": "%H", "MI": "%M", "SS": "%S", "US": "%f",
}  # fmt: skip

# DATE_DIFF units we support -> seconds in one unit. Months and years are not.
DATE_DIFF_SECONDS = {
    "D": 86400, "DD": 86400, "DDD": 86400, "DY": 86400, "DAY": 86400,
    "HH": 3600, "HH12": 3600, "HH24": 3600, "MI": 60, "SS": 1,
}  # fmt: skip

# PowerCenter datatype -> the broad kind that TRUNC and two-argument IIF care about.
KINDS = {
    "date/time": "date",
    "string": "string", "nstring": "string", "text": "string", "ntext": "string",
    "integer": "number", "small integer": "number", "bigint": "number",
    "decimal": "number", "double": "number", "real": "number",
}  # fmt: skip


def to_sql(tree, columns, types=None, variables=None):
    """Print a tree as DuckDB SQL.

    columns:   {name: SQL column to write for it}, e.g. {"PRICE_IN": "sq.price"}.
               Each must be a plain column; to put an expression there, use substitute().
    types:     {name: PowerCenter datatype}, needed to translate TRUNC and 2-argument IIF.
    variables: {name: MappingVariable} for the mapping's $$ variables.
    """
    return _Printer(columns, types or {}, variables or {}).sql(tree)


class _Printer:
    def __init__(self, columns, types, variables):
        self.columns = {name.upper(): sql for name, sql in columns.items()}
        self.types = {name.upper(): datatype for name, datatype in types.items()}
        self.variables = {name.upper(): variable for name, variable in variables.items()}

    def sql(self, node):
        if node.kind in ("number", "star"):
            return node.value
        if node.kind == "constant":
            return node.value.lower()
        if node.kind == "string":
            if re.search(r"\{[{%#]", node.value):
                raise Unsupported(f"string that dbt would read as Jinja: '{node.value}'")
            return f"'{node.value}'"
        if node.kind == "name":
            if node.value.upper() not in self.columns:
                raise Unsupported(f"unknown name {node.value} in expression")
            return self.columns[node.value.upper()]
        if node.kind == "variable":
            return _dbt_var(self.variable(node.value))
        if node.kind == "unary":
            keyword = "not " if node.value == "NOT" else node.value
            return keyword + self.wrap(node.args[0], ATOM)
        if node.kind == "binary":
            level = SQL_LEVELS[node.value]
            # a - (b - c) needs its parentheses; SQL also refuses a = b = c without them.
            left = self.wrap(node.args[0], level + 1 if level == SQL_LEVELS["="] else level)
            right = self.wrap(node.args[1], level + 1)
            return f"{left} {node.value.lower()} {right}"
        return self.call(node)

    def wrap(self, node, needed):
        """Print a child, in parentheses if it binds more loosely than `needed`."""
        level = ATOM
        if node.kind == "binary":
            level = SQL_LEVELS[node.value]
        elif node.kind == "unary":
            level = NOT_LEVEL if node.value == "NOT" else SIGN_LEVEL
        elif node.kind == "call" and node.value == "ISNULL":
            level = IS_NULL_LEVEL
        return f"({self.sql(node)})" if level < needed else self.sql(node)

    def call(self, node):
        """The SQL for one PowerCenter function."""
        function, args = node.value, node.args
        if function == "IIF":
            condition, then = self.sql(args[0]), self.sql(args[1])
            if len(args) == 3:
                otherwise = self.sql(args[2])
            else:  # PowerCenter's default depends on the type of the first value
                defaults = {"number": "0", "string": "''", "date": "null"}
                kind = self.kind_of(args[1])
                if kind not in defaults:
                    raise Unsupported("IIF with 2 arguments and a value of unknown type")
                otherwise = defaults[kind]
            return f"case when {condition} then {then} else {otherwise} end"
        if function == "ISNULL":
            return f"{self.wrap(args[0], ATOM)} is null"
        if function == "TRUNC":
            kind = self.kind_of(args[0])
            if kind == "date":
                return f"cast(date_trunc('day', {self.sql(args[0])}) as timestamp)"
            if kind == "number":
                return f"trunc({self.sql(args[0])})"
            raise Unsupported("TRUNC of a value that is not known to be a date or a number")
        if function == "TO_DATE":
            return f"strptime({self.sql(args[0])}, '{_date_format(args[1])}')"
        if function == "TO_CHAR":
            return f"strftime({self.sql(args[0])}, '{_date_format(args[1])}')"
        if function == "DATE_DIFF":
            # date1 - date2, with fractions. DuckDB's date_diff() only counts whole units.
            unit = args[2].value.upper()
            if args[2].kind != "string" or unit not in DATE_DIFF_SECONDS:
                raise Unsupported(f"DATE_DIFF unit {args[2].value}")
            first, second = self.sql(args[0]), self.sql(args[1])
            return f"((epoch({first}) - epoch({second})) / {DATE_DIFF_SECONDS[unit]})"
        # The rest have the same name and arguments in DuckDB.
        return f"{function.lower()}({', '.join(self.sql(a) for a in args)})"

    def variable(self, name):
        if name.upper() not in self.variables:
            raise Unsupported(f"{name} is not defined on this mapping")
        return self.variables[name.upper()]

    def kind_of(self, node):
        """Is this a date, a number or a string? None if we cannot tell."""
        if node.kind in ("number", "string"):
            return node.kind
        if node.kind == "name":
            return KINDS.get(self.types.get(node.value.upper()))
        if node.kind == "variable":
            return KINDS.get(self.variable(node.value).datatype)
        if node.kind == "call":
            if node.value == "TO_DATE":
                return "date"
            if node.value in ("TO_CHAR", "UPPER", "LTRIM", "RTRIM"):
                return "string"
            if node.value in ("SUM", "COUNT", "DATE_DIFF"):
                return "number"
            if node.value in ("TRUNC", "MIN", "MAX"):
                return self.kind_of(node.args[0])
            if node.value == "IIF":
                return self.kind_of(node.args[1])
        return None


def _date_format(node):
    """Translate a format string such as 'DD-MM-YY' into '%d-%m-%y'."""
    if node.kind != "string":
        raise Unsupported("date format that is not a fixed string")
    result = ""
    for part in re.findall(r"YYYY|YY|MM|DD|HH24|MI|SS|US|.", node.value, re.IGNORECASE):
        if part.upper() in DATE_CODES:
            result += DATE_CODES[part.upper()]
        elif part in "-/.:; ":
            result += part
        else:
            raise Unsupported(f"date format '{node.value}'")
    return result


def _dbt_var(variable):
    """A $$ variable as a dbt var(), defaulting to the mapping's default value.

    Override it when running dbt: --vars '{run_date: 2026-01-31}'
    """
    name = variable.name.lstrip("$").lower()
    default = variable.default
    kind = KINDS.get(variable.datatype)
    if kind == "date":
        try:
            moment = datetime.strptime(default, "%m/%d/%Y %H:%M:%S")
        except ValueError:
            raise Unsupported(f"{variable.name}: default date '{default}'") from None
        default = str(moment).removesuffix(" 00:00:00")
        return f"cast('{{{{ var('{name}', '{default}') }}}}' as timestamp)"
    if kind == "number" and re.fullmatch(r"-?\d+(\.\d+)?", default):
        return f"({{{{ var('{name}', {default}) }}}})"
    if kind == "string" and default and not re.search(r"['\\{}]", default):
        return f"'{{{{ var('{name}', '{default}') }}}}'"
    raise Unsupported(f"{variable.name}: {variable.datatype} variable with default '{default}'")
