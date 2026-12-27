import ast as py_ast
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import PurePosixPath

import tree_sitter
import tree_sitter_javascript
import tree_sitter_typescript

# Inisialisasi bahasa Tree-sitter sekali saja agar parsing cepat dan hemat memori
_JS_LANGUAGE = tree_sitter.Language(tree_sitter_javascript.language())
_TS_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_typescript())
_TSX_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_tsx())


@dataclass(slots=True)
class ImportInfo:
    """Informasi pernyataan import / require yang ditemukan pada file JS/TS."""

    source: str
    specifiers: list[str] = field(default_factory=list)
    line_number: int = 1


@dataclass(slots=True)
class FunctionInfo:
    """Informasi fungsi atau method yang diekstrak dari AST Tree-sitter."""

    name: str
    start_line: int
    end_line: int
    parameters: list[str] = field(default_factory=list)
    is_async: bool = False
    class_name: str | None = None


@dataclass(slots=True)
class ClassInfo:
    """Informasi class beserta daftar method di dalamnya."""

    name: str
    start_line: int
    end_line: int
    methods: list[FunctionInfo] = field(default_factory=list)


@dataclass(slots=True)
class FileASTSummary:
    """Ringkasan struktur sintaks (AST) untuk satu file JavaScript atau TypeScript."""

    file_path: str
    language: str
    imports: list[ImportInfo] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)


def _select_language(file_path: str) -> tuple[tree_sitter.Language, str]:
    """Memilih grammar Tree-sitter yang tepat berdasarkan ekstensi file."""
    suffix = PurePosixPath(file_path).suffix.lower()
    if suffix == ".tsx":
        return _TSX_LANGUAGE, "tsx"
    if suffix in {".ts", ".mts", ".cts"}:
        return _TS_LANGUAGE, "typescript"
    return _JS_LANGUAGE, "javascript"


def _node_text(node: tree_sitter.Node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _strip_quotes(text: str) -> str:
    if len(text) >= 2 and text[0] in {"'", '"', "`"} and text[-1] == text[0]:
        return text[1:-1]
    return text


def _extract_parameters(params_node: tree_sitter.Node | None, source_bytes: bytes) -> list[str]:
    """Mengambil daftar nama parameter dari node formal_parameters."""
    if params_node is None:
        return []
    params: list[str] = []
    for child in params_node.named_children:
        text = _node_text(child, source_bytes).strip()
        if text:
            params.append(text)
    return params


def _extract_import_specifiers(node: tree_sitter.Node, source_bytes: bytes) -> list[str]:
    """Mengambil nama simbol yang di-import dari import_clause."""
    specifiers: list[str] = []
    for child in node.named_children:
        if child.type == "import_clause":
            for item in child.named_children:
                if item.type == "identifier":
                    specifiers.append(_node_text(item, source_bytes))
                elif item.type == "namespace_import":
                    specifiers.append(_node_text(item, source_bytes))
                elif item.type == "named_imports":
                    for spec in item.named_children:
                        if spec.type == "import_specifier":
                            specifiers.append(_node_text(spec, source_bytes))
    return specifiers


def _is_async_node(node: tree_sitter.Node, source_bytes: bytes) -> bool:
    return any(
        child.type == "async" or _node_text(child, source_bytes) == "async"
        for child in node.children
    )


def _extract_class_info(class_node: tree_sitter.Node, source_bytes: bytes) -> ClassInfo:
    """Mengekstrak nama class dan seluruh method di dalam class_body."""
    name_node = class_node.child_by_field_name("name")
    class_name = _node_text(name_node, source_bytes) if name_node else "<anonymous>"
    methods: list[FunctionInfo] = []

    body_node = class_node.child_by_field_name("body")
    if body_node is not None:
        for member in body_node.named_children:
            if member.type == "method_definition":
                m_name_node = member.child_by_field_name("name")
                m_name = _node_text(m_name_node, source_bytes) if m_name_node else "<method>"
                m_params = _extract_parameters(
                    member.child_by_field_name("parameters"),
                    source_bytes,
                )
                methods.append(
                    FunctionInfo(
                        name=m_name,
                        start_line=member.start_point[0] + 1,
                        end_line=member.end_point[0] + 1,
                        parameters=m_params,
                        is_async=_is_async_node(member, source_bytes),
                        class_name=class_name,
                    )
                )

    return ClassInfo(
        name=class_name,
        start_line=class_node.start_point[0] + 1,
        end_line=class_node.end_point[0] + 1,
        methods=methods,
    )


def parse_js_ts_ast(file_path: str, source_code: str) -> FileASTSummary:
    """Mem-parse source code JS/TS dengan Tree-sitter untuk mengekstrak simbol utama."""
    language, lang_label = _select_language(file_path)
    parser = tree_sitter.Parser(language)
    source_bytes = source_code.encode("utf-8")
    tree = parser.parse(source_bytes)

    imports: list[ImportInfo] = []
    classes: list[ClassInfo] = []
    functions: list[FunctionInfo] = []

    def visit(node: tree_sitter.Node) -> None:
        node_type = node.type

        if node_type == "import_statement":
            source_node = node.child_by_field_name("source")
            if source_node is not None:
                imports.append(
                    ImportInfo(
                        source=_strip_quotes(_node_text(source_node, source_bytes)),
                        specifiers=_extract_import_specifiers(node, source_bytes),
                        line_number=node.start_point[0] + 1,
                    )
                )
            return

        if node_type == "call_expression":
            fn_node = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            if fn_node is not None and args_node is not None:
                fn_name = _node_text(fn_node, source_bytes)
                if fn_name in {"require", "import"} and args_node.named_children:
                    first_arg = args_node.named_children[0]
                    if first_arg.type in {"string", "template_string"}:
                        imports.append(
                            ImportInfo(
                                source=_strip_quotes(_node_text(first_arg, source_bytes)),
                                specifiers=[],
                                line_number=node.start_point[0] + 1,
                            )
                        )

        if node_type in {"class_declaration", "class"}:
            cls_info = _extract_class_info(node, source_bytes)
            classes.append(cls_info)
            functions.extend(cls_info.methods)
            return

        if node_type in {"function_declaration", "generator_function_declaration"}:
            name_node = node.child_by_field_name("name")
            fn_name = _node_text(name_node, source_bytes) if name_node else "<anonymous>"
            functions.append(
                FunctionInfo(
                    name=fn_name,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    parameters=_extract_parameters(
                        node.child_by_field_name("parameters"),
                        source_bytes,
                    ),
                    is_async=_is_async_node(node, source_bytes),
                )
            )
            return

        if node_type == "variable_declarator":
            name_node = node.child_by_field_name("name")
            value_node = node.child_by_field_name("value")
            if (
                name_node is not None
                and value_node is not None
                and value_node.type in {"arrow_function", "function_expression", "function"}
            ):
                functions.append(
                    FunctionInfo(
                        name=_node_text(name_node, source_bytes),
                        start_line=value_node.start_point[0] + 1,
                        end_line=value_node.end_point[0] + 1,
                        parameters=_extract_parameters(
                            value_node.child_by_field_name("parameters"),
                            source_bytes,
                        ),
                        is_async=_is_async_node(value_node, source_bytes),
                    )
                )
                return

        for child in node.named_children:
            visit(child)

    visit(tree.root_node)

    return FileASTSummary(
        file_path=file_path,
        language=lang_label,
        imports=imports,
        classes=classes,
        functions=functions,
    )


def parse_python_ast(file_path: str, source_code: str) -> FileASTSummary:
    """Mengekstrak import, class, fungsi, dan method dari file Python menggunakan modul ast."""
    imports: list[ImportInfo] = []
    classes: list[ClassInfo] = []
    functions: list[FunctionInfo] = []

    try:
        tree = py_ast.parse(source_code)
    except SyntaxError:
        return FileASTSummary(file_path=file_path, language="python")

    def _extract_py_params(args: py_ast.arguments) -> list[str]:
        params = [a.arg for a in getattr(args, "posonlyargs", [])]
        params.extend(a.arg for a in args.args)
        if args.vararg:
            params.append(f"*{args.vararg.arg}")
        params.extend(a.arg for a in args.kwonlyargs)
        if args.kwarg:
            params.append(f"**{args.kwarg.arg}")
        return params

    for node in tree.body:
        if isinstance(node, py_ast.Import):
            for alias in node.names:
                imports.append(
                    ImportInfo(
                        source=alias.name,
                        specifiers=[alias.asname or alias.name],
                        line_number=node.lineno,
                    )
                )
        elif isinstance(node, py_ast.ImportFrom):
            prefix = "." * (node.level or 0)
            module = f"{prefix}{node.module or ''}"
            specs = [alias.name for alias in node.names]
            imports.append(
                ImportInfo(source=module, specifiers=specs, line_number=node.lineno)
            )
        elif isinstance(node, (py_ast.FunctionDef, py_ast.AsyncFunctionDef)):
            functions.append(
                FunctionInfo(
                    name=node.name,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    parameters=_extract_py_params(node.args),
                    is_async=isinstance(node, py_ast.AsyncFunctionDef),
                )
            )
        elif isinstance(node, py_ast.ClassDef):
            methods: list[FunctionInfo] = []
            for item in node.body:
                if isinstance(item, (py_ast.FunctionDef, py_ast.AsyncFunctionDef)):
                    method_info = FunctionInfo(
                        name=item.name,
                        start_line=item.lineno,
                        end_line=item.end_lineno or item.lineno,
                        parameters=_extract_py_params(item.args),
                        is_async=isinstance(item, py_ast.AsyncFunctionDef),
                        class_name=node.name,
                    )
                    methods.append(method_info)
                    functions.append(method_info)
            classes.append(
                ClassInfo(
                    name=node.name,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    methods=methods,
                )
            )

    return FileASTSummary(
        file_path=file_path,
        language="python",
        imports=imports,
        classes=classes,
        functions=functions,
    )


_JAVA_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([A-Za-z0-9_.*]+)\s*;")
_JAVA_CLASS_RE = re.compile(
    r"^\s*(?:public|protected|private|abstract|final|static|\s)*\b"
    r"(?:class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)
_JAVA_METHOD_RE = re.compile(
    r"^\s*(?:(?:public|protected|private|static|final|abstract|synchronized|native)\s+)+"
    r"(?:<[^>]+>\s+)?[A-Za-z0-9_<>\[\]., ?]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*"
    r"\(([^)]*)\)\s*(?:throws\s+[A-Za-z0-9_.,\s]+)?\{"
)


def parse_java_ast(file_path: str, source_code: str) -> FileASTSummary:
    """Mengekstrak import, class, dan method dari file Java secara struktural."""
    imports: list[ImportInfo] = []
    classes: list[ClassInfo] = []
    functions: list[FunctionInfo] = []

    lines = source_code.splitlines()
    current_class: str | None = None
    class_start_line = 1
    class_methods: list[FunctionInfo] = []
    brace_depth = 0
    class_depth = 0

    for idx, line in enumerate(lines, start=1):
        imp_match = _JAVA_IMPORT_RE.match(line)
        if imp_match:
            target = imp_match.group(1)
            imports.append(
                ImportInfo(
                    source=target,
                    specifiers=[target.rsplit(".", 1)[-1]],
                    line_number=idx,
                )
            )

        cls_match = _JAVA_CLASS_RE.match(line)
        if cls_match and current_class is None:
            current_class = cls_match.group(1)
            class_start_line = idx
            class_methods = []
            class_depth = brace_depth

        method_match = _JAVA_METHOD_RE.match(line)
        if method_match:
            method_name = method_match.group(1)
            raw_params = method_match.group(2).strip()
            params = [p.strip() for p in raw_params.split(",") if p.strip()] if raw_params else []
            # Estimasi akhir method berdasarkan keseimbangan kurung kurawal
            end_line = idx
            depth = line.count("{") - line.count("}")
            if depth > 0:
                for scan_idx in range(idx + 1, len(lines) + 1):
                    scan_line = lines[scan_idx - 1]
                    depth += scan_line.count("{") - scan_line.count("}")
                    end_line = scan_idx
                    if depth <= 0:
                        break
            fn_info = FunctionInfo(
                name=method_name,
                start_line=idx,
                end_line=end_line,
                parameters=params,
                is_async=False,
                class_name=current_class,
            )
            functions.append(fn_info)
            if current_class is not None:
                class_methods.append(fn_info)

        brace_depth += line.count("{") - line.count("}")
        if (
            current_class is not None
            and brace_depth <= class_depth
            and "{" not in line
            and "}" in line
        ):
            classes.append(
                ClassInfo(
                    name=current_class,
                    start_line=class_start_line,
                    end_line=idx,
                    methods=list(class_methods),
                )
            )
            current_class = None

    if current_class is not None:
        classes.append(
            ClassInfo(
                name=current_class,
                start_line=class_start_line,
                end_line=len(lines),
                methods=list(class_methods),
            )
        )

    return FileASTSummary(
        file_path=file_path,
        language="java",
        imports=imports,
        classes=classes,
        functions=functions,
    )


class _HTMLReferenceParser(HTMLParser):
    """Parser ringan HTML untuk mengekstrak referensi script/link dan blok script inline."""

    def __init__(self) -> None:
        super().__init__()
        self.imports: list[ImportInfo] = []
        self.inline_scripts: list[FunctionInfo] = []
        self._in_script = False
        self._script_start_line = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        line_no, _ = self.getpos()
        tag_lower = tag.lower()
        if tag_lower == "script":
            src = attr_map.get("src", "").strip()
            if src:
                self.imports.append(
                    ImportInfo(source=src, specifiers=["script"], line_number=line_no)
                )
            else:
                self._in_script = True
                self._script_start_line = line_no
        elif tag_lower == "link":
            href = attr_map.get("href", "").strip()
            if href:
                self.imports.append(
                    ImportInfo(source=href, specifiers=["link"], line_number=line_no)
                )

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_script:
            end_line, _ = self.getpos()
            self.inline_scripts.append(
                FunctionInfo(
                    name="<inline-script>",
                    start_line=self._script_start_line,
                    end_line=end_line,
                )
            )
            self._in_script = False


def parse_html_ast(file_path: str, source_code: str) -> FileASTSummary:
    """Mengekstrak referensi aset eksternal (<script src>, <link href>) dan inline script HTML."""
    parser = _HTMLReferenceParser()
    try:
        parser.feed(source_code)
        parser.close()
    except Exception:
        pass
    return FileASTSummary(
        file_path=file_path,
        language="html",
        imports=parser.imports,
        classes=[],
        functions=parser.inline_scripts,
    )


def parse_file_ast(
    file_path: str,
    source_code: str,
    language: str | None = None,
) -> FileASTSummary:
    """Dispatcher parser AST sesuai bahasa file (JS/TS/React, Python, Java, HTML)."""
    suffix = PurePosixPath(file_path).suffix.lower()
    lang = language or ""
    if lang == "python" or suffix in {".py", ".pyi"}:
        return parse_python_ast(file_path, source_code)
    if lang == "java" or suffix == ".java":
        return parse_java_ast(file_path, source_code)
    if lang == "html" or suffix in {".html", ".htm"}:
        return parse_html_ast(file_path, source_code)
    return parse_js_ts_ast(file_path, source_code)


def find_touched_symbols(
    ast_summary: FileASTSummary,
    changed_lines: set[int],
) -> list[FunctionInfo]:
    """Menemukan fungsi atau method yang baris kodenya ikut tersentuh perubahan PR."""
    if not changed_lines:
        return []
    touched: list[FunctionInfo] = []
    for fn in ast_summary.functions:
        if any(fn.start_line <= line <= fn.end_line for line in changed_lines):
            touched.append(fn)
    return touched
