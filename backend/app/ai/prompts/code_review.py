from app.analyzer.repository import RepositoryContextPackage
from app.analyzer.static_analysis import StaticFinding


def _escape_delimiter_tags(text: str) -> str:
    """Menetralkan tag penutup XML agar untrusted code tidak keluar dari blok pembatas."""
    return text.replace("</untrusted_repository_code>", "&lt;/untrusted_repository_code&gt;")


def build_review_user_prompt(
    context: RepositoryContextPackage,
    static_findings: list[StaticFinding] | None = None,
) -> str:
    """Merakit user prompt terstruktur berisi metadata PR, diff, kode, dan static scan.

    Seluruh source code dibungkus dalam tag <untrusted_repository_code> untuk memisahkan
    instruksi sistem dari data repository yang tidak tepercaya (Section 6.13).
    """
    langs_str = ", ".join(context.languages) if context.languages else "JavaScript/TypeScript"
    sections: list[str] = [
        "Analyze the following Pull Request.",
        "",
        f"REPOSITORY: {context.repository_full_name}",
        f"LANGUAGES: {langs_str}",
        f"TARGET COMMIT: {context.head_sha}",
        "",
    ]

    # 1. Static Analysis Results (sinyal deterministik untuk membantu reasoning LLM)
    sections.append("STATIC ANALYSIS RESULTS:")
    if static_findings:
        for sf in static_findings:
            sections.append(
                f"- [{sf.tool}/{sf.severity}/{sf.category}] "
                f"{sf.file_path}:{sf.line_number} | {sf.title} | evidence: {sf.evidence}"
            )
    else:
        sections.append("- None")
    sections.append("")

    # 2. Bungkus seluruh konten kode repository sebagai untrusted data
    sections.append("<untrusted_repository_code>")

    sections.append("=== PR DIFFS ===")
    for changed in context.changed_files:
        touched_names = [
            f"{sym.class_name + '.' if sym.class_name else ''}{sym.name}()"
            for sym in changed.touched_symbols
        ]
        sections.append(f"FILE: {changed.file_path} ({changed.language})")
        if touched_names:
            sections.append(f"TOUCHED SYMBOLS: {', '.join(touched_names)}")
        sections.append("CHANGED LINES (RIGHT): " + str(sorted(changed.diff.changed_line_numbers)))
        sections.append(_escape_delimiter_tags(changed.diff.raw_patch))
        sections.append("")

    sections.append("=== NUMBERED CHANGED FILES ===")
    for changed in context.changed_files:
        if changed.numbered_content:
            sections.append(f"FILE: {changed.file_path}")
            sections.append(_escape_delimiter_tags(changed.numbered_content))
            sections.append("")

    if context.related_files:
        sections.append("=== RELATED REPOSITORY CONTEXT ===")
        for rel in context.related_files:
            sections.append(f"FILE: {rel.file_path} (imported by {rel.imported_by})")
            sections.append(_escape_delimiter_tags(rel.numbered_content))
            sections.append("")

    sections.append("</untrusted_repository_code>")
    sections.append("")
    sections.append(
        "Analyze only issues supported by concrete evidence in the supplied code. "
        "Return structured JSON findings matching the schema."
    )
    return "\n".join(sections)
