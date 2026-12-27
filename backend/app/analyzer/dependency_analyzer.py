from pathlib import PurePosixPath

from app.analyzer.ast_parser import ImportInfo

# Urutan ekstensi yang dicoba saat me-resolve import JS/TS tanpa ekstensi eksplisit
RESOLVE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs")
INDEX_FILES = tuple(f"index{ext}" for ext in RESOLVE_EXTENSIONS)


def _normalize_posix_path(path: PurePosixPath) -> str:
    """Menormalisasi path relatif (menghilangkan `.` dan `..`) secara aman tanpa akses OS."""
    parts: list[str] = []
    for part in path.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def _build_python_import_candidates(source_file_path: str, spec: str) -> list[str]:
    """Menghasilkan kandidat path file Python internal dari import dotted/relative."""
    candidates: list[str] = []
    if spec.startswith("."):
        dots = len(spec) - len(spec.lstrip("."))
        rel_mod = spec.lstrip(".")
        base_dir = PurePosixPath(source_file_path).parent
        for _ in range(max(dots - 1, 0)):
            base_dir = base_dir.parent
        rel_path = base_dir / rel_mod.replace(".", "/") if rel_mod else base_dir
        normalized = _normalize_posix_path(rel_path)
        if normalized:
            candidates.extend([f"{normalized}.py", f"{normalized}/__init__.py"])
        return candidates

    mod_path = spec.replace(".", "/")
    if not mod_path:
        return []
    candidates.extend(
        [
            f"{mod_path}.py",
            f"{mod_path}/__init__.py",
            f"src/{mod_path}.py",
            f"backend/{mod_path}.py",
        ]
    )
    return candidates


def _build_java_import_candidates(spec: str) -> list[str]:
    """Menghasilkan kandidat path file Java dari import class (mis. com.app.UserService)."""
    if (
        not spec
        or spec.endswith(".*")
        or spec.startswith(("java.", "javax.", "jakarta.", "org.junit"))
    ):
        return []
    rel = spec.replace(".", "/") + ".java"
    return [f"src/main/java/{rel}", f"app/src/main/java/{rel}", rel]


def _build_html_asset_candidates(source_file_path: str, spec: str) -> list[str]:
    """Menghasilkan kandidat path file lokal dari tag <script src> / <link href> di HTML."""
    if spec.startswith(("http://", "https://", "//", "data:", "#")):
        return []
    clean = spec.split("?", 1)[0].split("#", 1)[0].strip()
    if not clean:
        return []
    if clean.startswith("/"):
        norm = _normalize_posix_path(PurePosixPath(clean.lstrip("/")))
        return [norm, f"public/{norm}", f"static/{norm}"] if norm else []
    norm = _normalize_posix_path(PurePosixPath(source_file_path).parent / clean)
    return [norm] if norm else []


def build_import_candidate_paths(source_file_path: str, import_specifier: str) -> list[str]:
    """Menghasilkan daftar kandidat path file di repository dari sebuah import.

    Mendukung JS/TS/React, Python, Java, dan referensi aset lokal HTML.
    """
    spec = import_specifier.strip()
    if not spec:
        return []

    suffix = PurePosixPath(source_file_path).suffix.lower()
    if suffix in {".py", ".pyi"}:
        return _build_python_import_candidates(source_file_path, spec)
    if suffix == ".java":
        return _build_java_import_candidates(spec)
    if suffix in {".html", ".htm"}:
        return _build_html_asset_candidates(source_file_path, spec)

    base_target: PurePosixPath | None = None
    if spec.startswith("."):
        parent_dir = PurePosixPath(source_file_path).parent
        base_target = parent_dir / spec
    elif spec.startswith("@/"):
        base_target = PurePosixPath("src") / spec.removeprefix("@/")
    elif spec.startswith("src/"):
        base_target = PurePosixPath(spec)
    else:
        # Import package pihak ketiga (npm), bukan file internal repository
        return []

    normalized = _normalize_posix_path(base_target)
    if not normalized:
        return []

    candidates: list[str] = []
    # Jika sudah punya ekstensi (mis. ./Payment.js atau ./Payment.ts), prioritaskan path persis
    if PurePosixPath(normalized).suffix:
        candidates.append(normalized)
        # TypeScript ESM sering meng-import `.js` padahal file aslinya `.ts`
        if normalized.endswith(".js"):
            candidates.append(normalized[:-3] + ".ts")
            candidates.append(normalized[:-3] + ".tsx")
        return candidates

    for ext in RESOLVE_EXTENSIONS:
        candidates.append(f"{normalized}{ext}")
    for index_file in INDEX_FILES:
        candidates.append(f"{normalized}/{index_file}")

    # Khusus alias `@/` yang mungkin merujuk ke root alih-alih `src/`
    if spec.startswith("@/"):
        root_rel = _normalize_posix_path(PurePosixPath(spec.removeprefix("@/")))
        for ext in RESOLVE_EXTENSIONS:
            candidates.append(f"{root_rel}{ext}")
        for index_file in INDEX_FILES:
            candidates.append(f"{root_rel}/{index_file}")

    return candidates


def resolve_related_files(
    source_file_path: str,
    imports: list[ImportInfo],
    known_repo_paths: set[str] | None = None,
    *,
    max_related: int = 8,
) -> list[str]:
    """Menentukan daftar path file terkait berdasarkan import dari file yang berubah.

    Jika `known_repo_paths` tersedia, hanya path yang benar-benar ada di repository
    yang dipilih. Jika tidak, kandidat utama (`.ts`/`.tsx`/`.js`) dikembalikan untuk
    dicoba diambil melalui GitHub Contents API pada commit SHA terkait.
    """
    resolved: list[str] = []
    seen: set[str] = {source_file_path}

    for imp in imports:
        candidates = build_import_candidate_paths(source_file_path, imp.source)
        if not candidates:
            continue

        if known_repo_paths is not None:
            matched = next((c for c in candidates if c in known_repo_paths), None)
            if matched and matched not in seen:
                seen.add(matched)
                resolved.append(matched)
        else:
            # Tanpa daftar tree repo, ambil 2 kandidat teratas (.ts dan .js) untuk dicoba fetch
            for candidate in candidates[:3]:
                if candidate not in seen:
                    seen.add(candidate)
                    resolved.append(candidate)
                    break

        if len(resolved) >= max_related:
            break

    return resolved
