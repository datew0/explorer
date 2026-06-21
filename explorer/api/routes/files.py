from fastapi import APIRouter, Query, Depends

from explorer.core.explorer import Explorer
from explorer.fsnavigator.schemas import FileContent, DirectoryContent, GrepResponse, GlobResponse
from explorer.api.dependencies import get_explorer

from pathlib import Path

router = APIRouter()

@router.get("/files", response_model=FileContent)
def get_file(path: Path,
    start: int = Query(
        1,
        gt=0,
        description="Номер начальной строки",
    ),
    limit: int | None = Query(
        default=None,
        gt=0,
        description="Количество возвращаемых строк",
    ),
    explorer: Explorer = Depends(get_explorer)
):
    return explorer.read_file(path, start, limit)

@router.get("/directories", response_model=DirectoryContent)
def get_dir(path: Path,
    limit: int | None = Query(default=None, ge=0, le=1000),
    explorer: Explorer = Depends(get_explorer)
):
    return explorer.list_directory(path, limit)

@router.get("/grep", response_model=GrepResponse)
def grep_files(
    pattern: str,
    path: Path | None = Query(default=None, description="Директория поиска (по умолчанию — project_path)"),
    glob: str | None = Query(default=None, description="Glob-фильтр файлов, например *.c"),
    explorer: Explorer = Depends(get_explorer),
):
    return explorer.grep_files(pattern, path, glob)

@router.get("/glob", response_model=GlobResponse)
def glob_files(
    pattern: str = Query(description="Glob-паттерн относительно path"),
    path: Path | None = Query(default=None, description="Базовая директория (по умолчанию — project_path)"),
    explorer: Explorer = Depends(get_explorer),
):
    return explorer.glob_files(pattern, path)
