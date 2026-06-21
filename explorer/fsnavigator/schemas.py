from pydantic import BaseModel
from typing import Literal
from pathlib import Path

class FileContent(BaseModel):
    path: Path
    start_line: int
    end_line: int
    total_lines: int
    content: list[str]

class DirectoryEntry(BaseModel):
    name: str
    type: Literal[
        "file",
        "directory",
        "symlink",
        "other",
    ]

class DirectoryContent(BaseModel):
    path: Path
    total_entries: int
    truncated: bool
    entries: list[DirectoryEntry]


class GrepMatch(BaseModel):
    path: str
    line: int
    text: str

class GrepResponse(BaseModel):
    matches: list[GrepMatch]


class GlobEntry(BaseModel):
    path: str
    is_dir: bool

class GlobResponse(BaseModel):
    entries: list[GlobEntry]