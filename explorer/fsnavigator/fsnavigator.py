import logging
import re
from pathlib import Path

from explorer.fsnavigator.schemas import (
    FileContent, DirectoryEntry, DirectoryContent,
    GrepMatch, GrepResponse, GlobEntry, GlobResponse,
)


logger = logging.getLogger(__name__)


class FSNavigator:

    @staticmethod
    def _normalize_path(path: Path) -> Path:
        return path.expanduser().resolve()
    
    @staticmethod
    def read_file(path: Path, start: int = 1, limit: int | None = None) -> FileContent:

        if start <= 0:
            raise ValueError(
                "Недопустимое значение: start должен быть > 0"
            )

        if limit is not None and limit <= 0:
            raise ValueError(
                "Недопустимое значение: limit должен быть > 0"
            )

        path = FSNavigator._normalize_path(path)

        if not path.exists():
            raise FileNotFoundError("Файл не существует")

        if not path.is_file():
            raise IsADirectoryError(
                "Путь не указывает на файл"
            )

        lines = path.read_text().splitlines()

        start_index = start - 1

        if start_index >= len(lines):
            chunk = []
        elif limit is None:
            chunk = lines[start_index:]
        else:
            chunk = lines[start_index:start_index + limit]

        end_line = start_index + len(chunk)

        return FileContent(
            path=path,
            start_line=start,
            end_line=end_line,
            total_lines=len(lines),
            content=chunk,
        )
    
    @staticmethod
    def list_directory(path: Path, limit: int | None = None) -> DirectoryContent:

        if limit is not None and limit <= 0:
            raise ValueError("Недопустимое значение: limit должен быть > 0")

        path = FSNavigator._normalize_path(path)

        if not path.exists():
            raise FileNotFoundError("Директория не существует")

        if not path.is_dir():
            raise NotADirectoryError("Путь не указывает на директорию")

        entries: list[DirectoryEntry] = []

        for entry in sorted(
            path.iterdir(),
            key=lambda p: (
                not p.is_dir(),
                p.name.lower(),
            ),
        ):

            if entry.is_symlink():
                entry_type = "symlink"
            elif entry.is_file():
                entry_type = "file"
            elif entry.is_dir():
                entry_type = "directory"
            else:
                entry_type = "other"

            entries.append(
                DirectoryEntry(
                    name=entry.name,
                    type=entry_type
                )
            )

        return DirectoryContent(
            path=path,
            total_entries=len(entries),
            truncated = limit is not None and len(entries) > limit,
            entries = entries[:limit],
        )

    @staticmethod
    def grep(pattern: str, base_path: Path, glob_pattern: str | None = None) -> GrepResponse:
        base_path = FSNavigator._normalize_path(base_path)

        if not base_path.exists():
            raise FileNotFoundError("Путь не существует")

        try:
            compiled = re.compile(pattern)
        except re.error as e:
            raise ValueError(f"Некорректный regex: {e}") from e

        if base_path.is_file():
            files: list[Path] = [base_path]
        else:
            files = [f for f in base_path.rglob(glob_pattern or "*") if f.is_file()]

        matches: list[GrepMatch] = []
        for file in files:
            try:
                raw = file.read_bytes()
                if b"\x00" in raw[:8192]:
                    continue
                for i, line in enumerate(raw.decode(errors="replace").splitlines(), 1):
                    if compiled.search(line):
                        matches.append(GrepMatch(path=str(file), line=i, text=line))
            except Exception:
                continue

        return GrepResponse(matches=matches)

    @staticmethod
    def glob(pattern: str, base_path: Path) -> GlobResponse:
        base_path = FSNavigator._normalize_path(base_path)

        if not base_path.exists():
            raise FileNotFoundError("Путь не существует")

        if not base_path.is_dir():
            raise NotADirectoryError("Путь не указывает на директорию")

        entries = [
            GlobEntry(path=str(p), is_dir=p.is_dir())
            for p in base_path.glob(pattern)
        ]
        return GlobResponse(entries=entries)