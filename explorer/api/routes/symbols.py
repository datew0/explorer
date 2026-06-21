from pathlib import Path

from fastapi import APIRouter, Depends, Query

from explorer.cparser.schemas import (
    CallSitesResponse,
    EnclosingFunctionResponse,
    SymbolDefinitionsResponse,
    SymbolReferencesResponse,
)
from explorer.core.explorer import Explorer
from explorer.api.dependencies import get_explorer

router = APIRouter()


@router.get("/definitions", response_model=SymbolDefinitionsResponse)
def find_symbol_definitions(
    path: Path,
    symbol: str,
    line: int = 0,
    explorer: Explorer = Depends(get_explorer),
):
    return explorer.find_symbol_definitions(path, symbol, line)


@router.get("/references", response_model=SymbolReferencesResponse)
def find_symbol_references(
    path: Path,
    symbol: str,
    line: int = 0,
    explorer: Explorer = Depends(get_explorer),
):
    return explorer.find_symbol_references(path, symbol, line)


@router.get("/call-sites", response_model=CallSitesResponse)
def find_call_sites(
    function: str,
    path: Path | None = Query(default=None, description="Файлом или директория поиска"),
    explorer: Explorer = Depends(get_explorer),
):
    return explorer.find_call_sites(function, path)


@router.get("/enclosing-function", response_model=EnclosingFunctionResponse)
def find_enclosing_function(
    path: Path,
    line: int = Query(ge=1, description="Номер строки, начиная с 1"),
    explorer: Explorer = Depends(get_explorer),
):
    return explorer.find_enclosing_function(path, line)
