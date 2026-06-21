import logging
from pathlib import Path

from explorer.cparser.cparser import CParser
from explorer.fsnavigator.fsnavigator import FSNavigator
from explorer.fsnavigator.schemas import FileContent, DirectoryContent, GrepResponse, GlobResponse
from explorer.cparser.schemas import (
    CallSitesResponse,
    EnclosingFunctionResponse,
    SymbolDefinitionsResponse,
    SymbolReferencesResponse,
)
from explorer.core.config import ExplorerConfig

logger = logging.getLogger(__name__)

class Explorer:
    cparser: CParser

    config: ExplorerConfig

    def __init__(self, config: ExplorerConfig):
        self.config = config

        self.cparser = CParser(
            project_path=self.config.project_path,
            libclang_path=self.config.libclang_path)
        

    @staticmethod
    def _normalize_path(path: Path) -> Path:
        return path.expanduser().resolve()
    
    def _assert_path_allowed(self, path: Path) -> None:
        if not any(
            path.is_relative_to(a_path)
            for a_path in self.config.allowed_paths
        ):
            raise PermissionError(f"Отказано в доступе к пути: {path}")
    
    @staticmethod
    def _normalize_limit(limit: int | None, default_limit: int, max_limit: int) -> int:

        if default_limit <= 0:
            raise ValueError("Недопустимое значение: default_limit <= 0")

        if max_limit <= 0:
            raise ValueError("Недопустимое значение: max_limit <= 0")

        if default_limit > max_limit:
            raise ValueError("Недопустимое значение: default_limit > max_limit")

        if limit is None:
            return default_limit

        if limit < 0:
            raise ValueError("Недопустимое значение: limit < 0")

        if limit == 0:
            return max_limit

        return min(limit, max_limit)
    
    def _normalize_file_limit(self, limit: int | None) -> int:
        return self._normalize_limit(
            limit=limit,
            default_limit=self.config.default_file_limit,
            max_limit=self.config.max_file_limit,
        )
    
    def _normalize_dir_limit(self, limit: int | None) -> int:
        return self._normalize_limit(
            limit=limit,
            default_limit=self.config.default_dir_limit,
            max_limit=self.config.max_dir_limit,
        )

    def read_file(self, path: Path, start: int, limit: int | None) -> FileContent:
        path = self._normalize_path(path)
        self._assert_path_allowed(path)
        limit = self._normalize_file_limit(limit)

        return FSNavigator.read_file(path, start, limit)


    def list_directory(self, path: Path, limit: int | None) -> DirectoryContent:
        path = self._normalize_path(path)
        self._assert_path_allowed(path)
        limit = self._normalize_dir_limit(limit)

        return FSNavigator.list_directory(path, limit)

    def grep_files(self, pattern: str, path: Path | None, glob_pattern: str | None) -> GrepResponse:
        if path is None:
            path = self.config.project_path
        else:
            path = self._normalize_path(path)
            self._assert_path_allowed(path)
        return FSNavigator.grep(pattern, path, glob_pattern)

    def glob_files(self, pattern: str, path: Path | None) -> GlobResponse:
        if path is None:
            path = self.config.project_path
        else:
            path = self._normalize_path(path)
            self._assert_path_allowed(path)
        return FSNavigator.glob(pattern, path)

    def find_symbol_definitions(self, src_file: Path, symbol: str, line: int = 0) -> SymbolDefinitionsResponse:
        src_file = self._normalize_path(src_file)
        self._assert_path_allowed(src_file)

        return self.cparser.find_symbol_definitions(src_file=src_file,
                                                    symbol=symbol,
                                                    line=line)
        
    def find_symbol_references(self, src_file: Path, symbol: str, line: int) -> SymbolReferencesResponse:
        src_file = self._normalize_path(src_file)
        self._assert_path_allowed(src_file)

        return self.cparser.find_symbol_references(src_file=src_file,
                                                    symbol=symbol,
                                                    line=line)

    def find_call_sites(self, function: str, path: Path | None) -> CallSitesResponse:
        if path is not None:
            path = self._normalize_path(path)
            self._assert_path_allowed(path)

        return self.cparser.find_call_sites(function=function, path=path)

    def find_enclosing_function(self, src_file: Path, line: int) -> EnclosingFunctionResponse:
        src_file = self._normalize_path(src_file)
        self._assert_path_allowed(src_file)

        return self.cparser.find_enclosing_function(src_file=src_file, line=line)