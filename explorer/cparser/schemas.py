from pydantic import BaseModel
from pathlib import Path

class SymbolDefinition(BaseModel):
    name: str
    kind: str
    file: Path
    start_line: int
    end_line: int
    code_snippet: list[str]
    truncated: bool

class SymbolDefinitionsResponse(BaseModel):
    symbol: str
    matches: list[SymbolDefinition]


class SymbolReference(BaseModel):
    name: str
    kind: str
    file: Path
    line: int
    column: int
    code_line: str

class SymbolReferencesResponse(BaseModel):
    symbol: str
    truncated: bool
    references: list[SymbolReference]


class CallSite(BaseModel):
    function: str
    file: Path
    line: int
    column: int
    code_line: str
    caller: str | None = None


class CallSitesResponse(BaseModel):
    function: str
    truncated: bool
    call_sites: list[CallSite]


class EnclosingFunction(BaseModel):
    name: str
    signature: str
    kind: str
    file: Path
    start_line: int
    end_line: int


class EnclosingFunctionResponse(BaseModel):
    file: Path
    line: int
    function: EnclosingFunction | None