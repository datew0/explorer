import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from clang import cindex

from explorer.cparser.schemas import (
    CallSite,
    CallSitesResponse,
    EnclosingFunction,
    EnclosingFunctionResponse,
    SymbolDefinition,
    SymbolDefinitionsResponse,
    SymbolReference,
    SymbolReferencesResponse,
)

logger = logging.getLogger(__name__)

_SNIPPET_LINES_LIMIT = 10
_MAX_REFERENCES = 50
_MAX_CALL_SITES = 50
_PARSE_OPTS = cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD

_FUNCTION_LIKE_KINDS = (
    cindex.CursorKind.FUNCTION_DECL,
    cindex.CursorKind.CXX_METHOD,
    cindex.CursorKind.CONSTRUCTOR,
    cindex.CursorKind.DESTRUCTOR,
    cindex.CursorKind.FUNCTION_TEMPLATE,
    cindex.CursorKind.CONVERSION_FUNCTION,
)


class CParser:
    project_path: Path

    def __init__(self, project_path: Path, libclang_path: Path):
        self.project_path = project_path.expanduser().resolve()

        if not self.project_path.exists():
            raise FileNotFoundError(f"Указанный путь к проекту не существует: {self.project_path}")
        if not self.project_path.is_dir():
            raise NotADirectoryError(f"Путь к проекту не является директорией: {self.project_path}")

        self._setup_libclang(lib_path=libclang_path)
        self.comp_db = self._load_compilation_db(self.project_path)


    @staticmethod
    def _setup_libclang(lib_path: Path) -> None:
        if cindex.Config.loaded:
            return

        lib_path = lib_path.expanduser().resolve()
        if not lib_path.exists():
            raise FileNotFoundError(f"Путь к библиотеке libclang не существует: {lib_path}")
        if not lib_path.is_file():
            raise FileNotFoundError(f"Путь к библиотеке libclang не является файлом: {lib_path}")

        try:
            cindex.Config.set_library_file(str(lib_path))
            logger.debug("libclang загружен из %s", lib_path)
        except Exception as e:
            raise RuntimeError(f"Ошибка при загрузке libclang: {e}") from e

    @staticmethod
    def _load_compilation_db(project_path: Path) -> cindex.CompilationDatabase:
        project_path = project_path.expanduser().resolve()

        if not project_path.exists():
            raise FileNotFoundError(f"Путь не существует: {project_path}")
        if not project_path.is_dir():
            raise NotADirectoryError(f"Путь к проекту не является директорией: {project_path}")

        compdb_path = project_path / "compile_commands.json"
        if not compdb_path.exists():
            raise FileNotFoundError(f"Файл compile_commands.json не найден: {compdb_path}")

        try:
            comp_db = cindex.CompilationDatabase.fromDirectory(str(project_path))
            logger.debug("CompilationDB загружена из %s", project_path)
            return comp_db
        except Exception:
            logger.exception("Ошибка при загрузке CompilationDB")
            raise

    @staticmethod
    def _filter_clang_args(args):
        allowed_prefixes = ("-D", "-I", "-isystem", "-iquote", "-std=", "-include", "-imacros")
        pair_flags = {"-I", "-isystem", "-iquote", "-include", "-imacros"}

        result = []
        it = iter(range(len(args)))
        for i in it:
            arg = args[i]
            if arg == "--":
                break
            if arg in pair_flags:
                if i + 1 < len(args):
                    result.extend((arg, args[i + 1]))
                    next(it, None)
                continue
            if arg.startswith(allowed_prefixes):
                result.append(arg)
        return result

    def _compile_args(self, tu_file: Path) -> list[str] | None:
        cmds = self.comp_db.getCompileCommands(str(tu_file))
        if not cmds:
            return None
        return self._filter_clang_args(list(cmds[0].arguments)[1:])

    def _parse_tu(self, src_file: Path, *, strict: bool) -> cindex.TranslationUnit | None:
        # strict=False — тихий возврат None при любом сбое (используется при массовом обходе)
        if strict:
            src_file = src_file.expanduser().resolve()
            if not src_file.exists():
                raise FileNotFoundError(f"Файл не существует: {src_file}")
            if not src_file.is_file():
                raise IsADirectoryError(f"{src_file} не является файлом")

        args = self._compile_args(src_file)
        if args is None:
            if strict:
                raise RuntimeError(f"В CompilationDB отсутствует {src_file}")
            return None

        logger.debug("Парсинг %s с аргументами: %s", src_file, args)
        try:
            return cindex.Index.create().parse(str(src_file), args=args, options=_PARSE_OPTS)
        except Exception:
            logger.exception("Ошибка при парсинге %s", src_file)
            if strict:
                raise
            return None

    @staticmethod
    def _get_line_tokens(tu: cindex.TranslationUnit, src_file: Path, line: int) -> list[cindex.Token]:
        src_file = src_file.expanduser().resolve()

        if line <= 0:
            raise ValueError(f"Недопустимое значение line: {line}")

        try:
            line_text = src_file.read_text().splitlines()[line - 1]
        except IndexError:
            raise ValueError(f"Строка {line} отсутствует в {src_file}")

        start = tu.get_location(str(src_file), (line, 1))
        end = tu.get_location(str(src_file), (line, len(line_text) + 1))
        extent = cindex.SourceRange.from_locations(start, end)

        logger.debug("Извлечение токенов строки %d из %s", line, src_file)
        return list(tu.get_tokens(extent=extent))

    @staticmethod
    def _get_file_tokens(tu: cindex.TranslationUnit) -> list[cindex.Token]:
        src_file = tu.spelling
        tokens = [
            token
            for token in tu.get_tokens(extent=tu.cursor.extent)
            if token.location.file and token.location.file.name == src_file
        ]
        logger.debug("Извлечено %d токенов из TU", len(tokens))
        return tokens

    @staticmethod
    def _compile_pattern(symbol: str) -> re.Pattern[str]:
        try:
            return re.compile(symbol)
        except re.error as exc:
            raise ValueError(f"Некорректный regex: {symbol}") from exc

    @staticmethod
    def _tu_in_scope(tu_file: Path, scope: Path | None) -> bool:
        if scope is None:
            return True
        if scope.is_file():
            return tu_file == scope
        if scope.is_dir():
            try:
                tu_file.relative_to(scope)
                return True
            except ValueError:
                return False
        return False

    def _project_tus(self, scope: Path | None = None) -> set[Path]:
        tus: set[Path] = set()
        for command in self.comp_db.getAllCompileCommands():
            tu_file = Path(command.filename).expanduser().resolve()
            if self._tu_in_scope(tu_file, scope):
                tus.add(tu_file)
        return tus

    @staticmethod
    def _read_code_line(file_path: Path, line: int, cache: dict[Path, list[str]]) -> str:
        if file_path not in cache:
            try:
                cache[file_path] = file_path.read_text().splitlines()
            except Exception:
                logger.exception("Ошибка чтения файла %s", file_path)
                cache[file_path] = []
        lines = cache[file_path]
        return lines[line - 1] if 0 <= line - 1 < len(lines) else ""

    @staticmethod
    def _build_function_signature(cursor: cindex.Cursor) -> str:
        try:
            return_type = cursor.result_type.spelling
        except Exception:
            return_type = ""

        params: list[str] = []
        try:
            for arg in cursor.get_arguments():
                params.append(
                    f"{arg.type.spelling} {arg.spelling}".strip()
                    if arg.spelling
                    else arg.type.spelling
                )
        except Exception:
            logger.debug("Не удалось получить аргументы для %s", cursor.spelling)

        params_str = ", ".join(params)
        prefix = f"{return_type} " if return_type else ""
        return f"{prefix}{cursor.spelling}({params_str})"

    def find_symbol_definitions(
        self, src_file: Path, symbol: str, line: int = 0
    ) -> SymbolDefinitionsResponse:
        tu = self._parse_tu(src_file, strict=True)
        tokens = (
            self._get_line_tokens(tu=tu, src_file=src_file, line=line)
            if line
            else self._get_file_tokens(tu=tu)
        )

        logger.debug("Найдено %d токенов на строке %d", len(tokens), line)
        pattern = self._compile_pattern(symbol)

        results: list[SymbolDefinition] = []
        seen: set[tuple[str, int, int]] = set()

        for token in tokens:
            if not pattern.fullmatch(token.spelling):
                continue

            cursor = cindex.Cursor.from_location(tu, token.location)
            referenced = cursor.referenced or cursor.get_definition()
            if referenced is None:
                continue

            definition = referenced.get_definition() or referenced
            if definition.location.file is None:
                continue

            key = (definition.location.file.name, definition.location.line, definition.location.column)
            if key in seen:
                continue
            seen.add(key)

            logger.info(
                "Найдено определение symbol=%s -> %s:%d",
                symbol, definition.location.file.name, definition.location.line,
            )

            snippet_lines = Path(definition.location.file.name).read_text().splitlines()
            start_line = max(0, definition.extent.start.line - 1)
            real_end_line = definition.extent.end.line
            end_line = min(real_end_line, start_line + _SNIPPET_LINES_LIMIT)

            results.append(SymbolDefinition(
                name=token.spelling,
                kind=definition.kind.name,
                file=Path(definition.location.file.name),
                start_line=definition.extent.start.line,
                end_line=definition.extent.end.line,
                code_snippet=snippet_lines[start_line:end_line],
                truncated=end_line < real_end_line,
            ))

        logger.info("Найдено %d совпадений для symbol=%s в %s:%d", len(results), symbol, src_file, line)
        return SymbolDefinitionsResponse(symbol=symbol, matches=results)

    def _get_parameter_identity(self, cursor: cindex.Cursor) -> tuple[str, int] | None:
        if cursor.kind != cindex.CursorKind.PARM_DECL:
            return None

        parent = cursor.semantic_parent
        if parent is None:
            return None

        parent_definition = parent.get_definition() or parent
        parent_usr = parent_definition.canonical.get_usr()

        try:
            args = list(parent_definition.get_arguments())
        except Exception:
            return None

        for idx, arg in enumerate(args):
            if (
                arg.location.file == cursor.location.file
                and arg.location.line == cursor.location.line
                and arg.location.column == cursor.location.column
            ):
                return (parent_usr, idx)
        return None

    def _resolve_reference_targets(
        self, tu: cindex.TranslationUnit, tokens: list[cindex.Token], pattern: re.Pattern[str]
    ) -> tuple[set[str], set[tuple[str, int]]]:
        target_usrs: set[str] = set()
        target_params: set[tuple[str, int]] = set()

        for token in tokens:
            if not pattern.fullmatch(token.spelling):
                continue

            cursor = cindex.Cursor.from_location(tu, token.location)
            if cursor.spelling and not pattern.fullmatch(cursor.spelling):
                continue

            target = cursor.referenced or cursor.get_definition() or cursor
            definition = target.get_definition() or target

            param_identity = self._get_parameter_identity(definition)
            if param_identity is not None:
                target_params.add(param_identity)
                logger.debug("Идентифицирован параметр: %s", param_identity)
                continue

            canonical = definition.canonical or definition
            usr = canonical.get_usr()
            if usr:
                target_usrs.add(usr)

        return target_usrs, target_params

    def find_symbol_references(
        self, src_file: Path, symbol: str, line: int = 0
    ) -> SymbolReferencesResponse:
        tu = self._parse_tu(src_file, strict=True)
        tokens = (
            self._get_line_tokens(tu=tu, src_file=src_file, line=line)
            if line > 0
            else self._get_file_tokens(tu=tu)
        )
        logger.debug("Найдено %d токенов", len(tokens))

        pattern = self._compile_pattern(symbol)
        target_usrs, target_params = self._resolve_reference_targets(tu, tokens, pattern)

        if not target_usrs and not target_params:
            raise ValueError(f"Не удалось разрешить symbol={symbol}")

        logger.info(
            "Разрешено %d символов и %d параметров для symbol=%s",
            len(target_usrs), len(target_params), symbol,
        )

        file_cache: dict[Path, list[str]] = {}
        unique_tus = self._project_tus()
        logger.info("Сканирование %d уникальных TU", len(unique_tus))

        def matches(definition: cindex.Cursor) -> bool:
            param_identity = self._get_parameter_identity(definition)
            if param_identity is not None:
                return param_identity in target_params
            canonical = definition.canonical or definition
            return canonical.get_usr() in target_usrs

        def scan_tu(tu_file: Path) -> list[SymbolReference]:
            project_tu = self._parse_tu(tu_file, strict=False)
            if project_tu is None:
                return []

            local_results: list[SymbolReference] = []
            local_seen: set[tuple[str, int, int]] = set()

            def walk(cursor: cindex.Cursor) -> None:
                referenced = cursor.referenced or cursor.get_definition()
                if referenced is not None:
                    definition = referenced.get_definition() or referenced
                    if matches(definition):
                        location = cursor.location
                        if location.file is not None:
                            key = (location.file.name, location.line, location.column)
                            if key not in local_seen:
                                local_seen.add(key)
                                file_path = Path(location.file.name)
                                local_results.append(SymbolReference(
                                    name=cursor.spelling,
                                    kind=cursor.kind.name,
                                    file=file_path,
                                    line=location.line,
                                    column=location.column,
                                    code_line=self._read_code_line(file_path, location.line, file_cache),
                                ))

                for child in cursor.get_children():
                    walk(child)

            walk(project_tu.cursor)
            logger.debug("TU %s -> найдено %d обращений", tu_file, len(local_results))
            return local_results

        results, truncated = self._run_project_scan(
            unique_tus, scan_tu, key=lambda r: (str(r.file), r.line, r.column), limit=_MAX_REFERENCES,
        )

        logger.info("Найдено %d обращений к symbol=%s по проекту", len(results), symbol)
        return SymbolReferencesResponse(symbol=symbol, references=results, truncated=truncated)

    def find_call_sites(
        self, function: str, path: Path | None = None
    ) -> CallSitesResponse:
        # function — regex; path ограничивает обход до файла или директории
        pattern = self._compile_pattern(function)

        scope: Path | None = None
        if path is not None:
            scope = path.expanduser().resolve()
            if not scope.exists():
                raise FileNotFoundError(f"Путь не существует: {scope}")

        unique_tus = self._project_tus(scope)
        logger.info("Сканирование %d TU для поиска вызовов function=%s", len(unique_tus), function)

        file_cache: dict[Path, list[str]] = {}

        def scan_tu(tu_file: Path) -> list[CallSite]:
            project_tu = self._parse_tu(tu_file, strict=False)
            if project_tu is None:
                return []

            local_results: list[CallSite] = []
            local_seen: set[tuple[str, int, int]] = set()

            def walk(cursor: cindex.Cursor, enclosing: str | None) -> None:
                current = enclosing
                if (
                    cursor.kind in _FUNCTION_LIKE_KINDS
                    and cursor.is_definition()
                    and cursor.spelling
                ):
                    current = cursor.spelling

                if cursor.kind == cindex.CursorKind.CALL_EXPR:
                    callee = cursor.referenced or cursor.get_definition()
                    name = callee.spelling if callee is not None else cursor.spelling
                    location = cursor.location
                    if name and pattern.fullmatch(name) and location.file is not None:
                        key = (location.file.name, location.line, location.column)
                        if key not in local_seen:
                            local_seen.add(key)
                            file_path = Path(location.file.name)
                            local_results.append(CallSite(
                                function=name,
                                file=file_path,
                                line=location.line,
                                column=location.column,
                                code_line=self._read_code_line(file_path, location.line, file_cache),
                                caller=current,
                            ))

                for child in cursor.get_children():
                    walk(child, current)

            walk(project_tu.cursor, None)
            logger.debug("TU %s -> найдено %d вызовов", tu_file, len(local_results))
            return local_results

        results, truncated = self._run_project_scan(
            unique_tus, scan_tu, key=lambda r: (str(r.file), r.line, r.column), limit=_MAX_CALL_SITES,
        )

        logger.info("Найдено %d вызовов function=%s", len(results), function)
        return CallSitesResponse(function=function, truncated=truncated, call_sites=results)

    def find_enclosing_function(
        self, src_file: Path, line: int
    ) -> EnclosingFunctionResponse:
        if line < 1:
            raise ValueError(f"Недопустимое значение line: {line}")

        src_file_resolved = src_file.expanduser().resolve()
        tu = self._parse_tu(src_file_resolved, strict=True)

        best: cindex.Cursor | None = None
        best_span: int | None = None

        def walk(cursor: cindex.Cursor) -> None:
            nonlocal best, best_span
            if cursor.kind in _FUNCTION_LIKE_KINDS and cursor.is_definition():
                extent = cursor.extent
                start_file = extent.start.file
                if (
                    start_file is not None
                    and Path(start_file.name).resolve() == src_file_resolved
                    and extent.start.line <= line <= extent.end.line
                ):
                    span = extent.end.line - extent.start.line
                    if best_span is None or span < best_span:
                        best = cursor
                        best_span = span

            for child in cursor.get_children():
                walk(child)

        walk(tu.cursor)

        if best is None:
            logger.info("Содержащая функция для %s:%d не найдена", src_file_resolved, line)
            return EnclosingFunctionResponse(file=src_file_resolved, line=line, function=None)

        function_info = EnclosingFunction(
            name=best.spelling,
            signature=self._build_function_signature(best),
            kind=best.kind.name,
            file=Path(best.extent.start.file.name),
            start_line=best.extent.start.line,
            end_line=best.extent.end.line,
        )
        logger.info(
            "Содержащая функция для %s:%d -> %s (%d–%d)",
            src_file_resolved, line, function_info.name,
            function_info.start_line, function_info.end_line,
        )
        return EnclosingFunctionResponse(file=src_file_resolved, line=line, function=function_info)

    @staticmethod
    def _run_project_scan(tu_files, scan_tu, key, limit):
        results = []
        seen = set()
        truncated = False

        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as executor:
            futures = [executor.submit(scan_tu, tu_file) for tu_file in tu_files]
            for future in as_completed(futures):
                try:
                    items = future.result()
                except Exception:
                    logger.exception("Ошибка worker-потока")
                    continue

                for item in items:
                    k = key(item)
                    if k in seen:
                        continue
                    seen.add(k)
                    results.append(item)
                    if len(results) >= limit:
                        truncated = True
                        logger.warning("Достигнут лимит: %d", limit)
                        break
                if truncated:
                    break

        return results, truncated
