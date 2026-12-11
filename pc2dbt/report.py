"""The conversion report, and the same warnings as comments in the models."""

import textwrap


def outcome(model):
    """A converted model's outcome, as the report words it."""
    return "converted with warnings" if model.warnings or model.inherited else "converted"


def sql_comment(model):
    """The comment block at the top of a model's file. Empty if there are no warnings."""
    lines = []
    for warning in model.warnings:
        lines += ["", f"WARNING {warning.id} ({warning.kind}) at {warning.step}"]
        lines += textwrap.wrap(warning.what, 90, initial_indent="  ", subsequent_indent="  ")
        mitigation = f"Mitigation: {warning.mitigation}"
        lines += textwrap.wrap(mitigation, 90, initial_indent="  ", subsequent_indent="  ")
        lines += [f"      {line}" for line in warning.sql.splitlines()]
    if model.inherited:
        lines += ["", "Also affected by warnings in upstream models (see conversion_report.md):"]
        lines += [f"  {w.id} ({w.kind}) at {w.step}, in {name}" for name, w in model.inherited]

    comment = "".join(f"-- {line}".rstrip() + "\n" for line in lines)
    # dbt reads {{ }} and {% %} even inside a comment, so break them up.
    return comment.replace("{{", "{ {").replace("{%", "{ %").replace("{#", "{ #")


def conversion_report(models, skipped):
    """The text of conversion_report.md: every target, then every warning once."""
    with_warnings = sum(1 for m in models if outcome(m) == "converted with warnings")
    lines = [
        "# Conversion report",
        "",
        f"{len(models) + len(skipped)} targets: {len(models) - with_warnings} converted, "
        f"{with_warnings} converted with warnings, {len(skipped)} unsupported.",
        "",
        "A warning means the model computes what PowerCenter would compute, but that "
        "looks unintended. Nothing has been corrected.",
        "",
        "| Mapping | Target | Outcome | Own warnings | Through upstream models |",
        "|---|---|---|---|---|",
    ]
    for model in models:
        own = ", ".join(w.id for w in model.warnings)
        inherited = ", ".join(w.id for _, w in model.inherited)
        lines.append(
            f"| {model.mapping} | {model.name} | {outcome(model)} | {own} | {inherited} |"
        )
    for item in skipped:
        own = ", ".join(w.id for w in item.warnings)
        lines.append(f"| {item.mapping} | {item.target.lower()} | unsupported | {own} | |")

    if skipped:
        lines += ["", "## Unsupported", "", "No model was written for these targets.", ""]
        lines += [f"- **{s.target.lower()}** ({s.mapping}): {s.reason}" for s in skipped]

    # Every warning once, with the models it affects.
    warnings = {}  # id -> warning
    affected = {}  # id -> model or target names
    for model in models:
        for warning in model.warnings + [w for _, w in model.inherited]:
            warnings[warning.id] = warning
            affected.setdefault(warning.id, []).append(model.name)
    for item in skipped:
        for warning in item.warnings:
            warnings[warning.id] = warning
            affected.setdefault(warning.id, []).append(f"{item.target.lower()} (unsupported)")

    if warnings:
        lines += ["", "## Warnings"]
    for number in sorted(warnings, key=lambda i: int(i[1:])):
        warning = warnings[number]
        lines += [
            "",
            f"### {warning.id}. {warning.kind.capitalize()}: {warning.step}",
            "",
            f"Mapping `{warning.mapping}`. Affects: {', '.join(affected[number])}.",
            "",
            f"**What happens.** {warning.what}",
            "",
            f"**Mitigation.** {warning.mitigation}",
        ]
        if warning.sql:
            lines += ["", "```sql", warning.sql, "```"]
    return "\n".join(lines) + "\n"
