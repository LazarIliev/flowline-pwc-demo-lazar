"""Read a PowerCenter XML export into plain Python objects.

This is the intermediate representation: it describes what is in the file and
knows nothing about SQL. Names and values are kept exactly as the XML has them.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass
class Column:
    """A column of a source or target table."""

    name: str
    datatype: str


@dataclass
class Source:
    """A table definition that mappings read from."""

    name: str
    owner: str  # the database schema, e.g. RAW
    database: str  # PowerCenter's name for the database connection
    columns: list[Column]


@dataclass
class Target:
    """A table definition that mappings write to."""

    name: str
    columns: list[Column]


@dataclass
class Port:
    """A column on a transformation."""

    name: str
    port_type: str  # e.g. INPUT, OUTPUT, INPUT/OUTPUT, LOCAL VARIABLE
    datatype: str
    expression: str  # empty if the port has none
    expression_type: str  # e.g. GENERAL or GROUPBY
    group: str  # router and union: the group this port belongs to
    ref_field: str  # router: the input port an output port copies
    is_sort_key: bool
    sort_direction: str
    default_value: str  # what PowerCenter uses for a NULL input or a failed calculation


@dataclass
class Group:
    """A named set of ports on a router or union."""

    name: str
    group_type: str  # INPUT, OUTPUT or OUTPUT/DEFAULT
    order: int
    expression: str  # router: the condition rows must meet


@dataclass
class Transformation:
    """One processing step. Ports are in the order the XML lists them."""

    name: str
    type: str  # e.g. Source Qualifier, Expression, Custom Transformation
    template: str  # says which kind of Custom Transformation, e.g. Union
    ports: list[Port]
    groups: list[Group]
    attributes: dict[str, str]  # settings such as filter or join conditions
    field_dependencies: list[tuple[str, str]]  # union: (input port, output port)


@dataclass
class Instance:
    """One use of a source, target or transformation inside a mapping."""

    name: str
    kind: str  # SOURCE, TARGET or TRANSFORMATION
    type: str  # e.g. Source Definition, Source Qualifier
    definition: str  # name of the Source, Target or Transformation it uses
    attributes: dict[str, str]  # settings on this instance, such as Pre SQL
    associated_sources: list[str]  # source qualifier: the source instances it reads


@dataclass
class Connector:
    """A link from one instance's port to another instance's port."""

    from_instance: str
    from_port: str
    to_instance: str
    to_port: str


@dataclass
class MappingVariable:
    """A $$ variable or parameter defined on a mapping."""

    name: str
    datatype: str
    default: str


@dataclass
class Mapping:
    """A graph of instances joined by connectors."""

    name: str
    transformations: dict[str, Transformation]
    instances: dict[str, Instance]
    connectors: list[Connector]
    variables: list[MappingVariable]

    def incoming(self, instance_name):
        """Connectors that carry data into an instance."""
        return [c for c in self.connectors if c.to_instance == instance_name]

    def outgoing(self, instance_name):
        """Connectors that carry data out of an instance."""
        return [c for c in self.connectors if c.from_instance == instance_name]


@dataclass
class Repository:
    """Everything we read from one XML file. Sources and targets are keyed by name."""

    folder: str
    sources: dict[str, Source]
    targets: dict[str, Target]
    mappings: list[Mapping]


def parse_file(path):
    """Parse a PowerCenter XML export."""
    root = ET.parse(path).getroot()
    folders = root.findall("REPOSITORY/FOLDER")
    if len(folders) != 1:
        raise ValueError(f"expected exactly one FOLDER in the export, found {len(folders)}")
    folder = folders[0]
    return Repository(
        folder=folder.get("NAME"),
        sources=_by_name(_parse_source(e) for e in folder.findall("SOURCE")),
        targets=_by_name(_parse_target(e) for e in folder.findall("TARGET")),
        mappings=[_parse_mapping(e) for e in folder.findall("MAPPING")],
    )


def _by_name(items):
    """Index items by name, refusing duplicates rather than silently dropping one."""
    result = {}
    for item in items:
        if item.name in result:
            raise ValueError(f"two definitions are called {item.name}")
        result[item.name] = item
    return result


def _parse_source(element):
    return Source(
        name=element.get("NAME"),
        owner=element.get("OWNERNAME", ""),
        database=element.get("DBDNAME", ""),
        columns=[Column(f.get("NAME"), f.get("DATATYPE")) for f in element.findall("SOURCEFIELD")],
    )


def _parse_target(element):
    return Target(
        name=element.get("NAME"),
        columns=[Column(f.get("NAME"), f.get("DATATYPE")) for f in element.findall("TARGETFIELD")],
    )


def _parse_mapping(element):
    return Mapping(
        name=element.get("NAME"),
        transformations=_by_name(
            _parse_transformation(e) for e in element.findall("TRANSFORMATION")
        ),
        instances=_by_name(_parse_instance(e) for e in element.findall("INSTANCE")),
        connectors=[
            Connector(
                from_instance=c.get("FROMINSTANCE"),
                from_port=c.get("FROMFIELD"),
                to_instance=c.get("TOINSTANCE"),
                to_port=c.get("TOFIELD"),
            )
            for c in element.findall("CONNECTOR")
        ],
        variables=[
            MappingVariable(v.get("NAME"), v.get("DATATYPE"), v.get("DEFAULTVALUE", ""))
            for v in element.findall("MAPPINGVARIABLE")
        ],
    )


def _parse_transformation(element):
    return Transformation(
        name=element.get("NAME"),
        type=element.get("TYPE"),
        template=element.get("TEMPLATENAME", ""),
        ports=[_parse_port(e) for e in element.findall("TRANSFORMFIELD")],
        groups=[
            Group(
                name=g.get("NAME"),
                group_type=g.get("TYPE"),
                order=int(g.get("ORDER")),
                expression=g.get("EXPRESSION", ""),
            )
            for g in element.findall("GROUP")
        ],
        attributes=_parse_attributes(element),
        field_dependencies=[
            (d.get("INPUTFIELD"), d.get("OUTPUTFIELD"))
            for d in element.findall("FIELDDEPENDENCY")
        ],
    )


def _parse_port(element):
    return Port(
        name=element.get("NAME"),
        port_type=element.get("PORTTYPE"),
        datatype=element.get("DATATYPE"),
        expression=element.get("EXPRESSION", ""),
        expression_type=element.get("EXPRESSIONTYPE", ""),
        group=element.get("GROUP", ""),
        ref_field=element.get("REF_FIELD", ""),
        is_sort_key=element.get("ISSORTKEY") == "YES",
        sort_direction=element.get("SORTDIRECTION", ""),
        default_value=element.get("DEFAULTVALUE", ""),
    )


def _parse_instance(element):
    return Instance(
        name=element.get("NAME"),
        kind=element.get("TYPE"),
        type=element.get("TRANSFORMATION_TYPE"),
        definition=element.get("TRANSFORMATION_NAME"),
        attributes=_parse_attributes(element),
        associated_sources=[a.get("NAME") for a in element.findall("ASSOCIATED_SOURCE_INSTANCE")],
    )


def _parse_attributes(element):
    return {a.get("NAME"): a.get("VALUE", "") for a in element.findall("TABLEATTRIBUTE")}
