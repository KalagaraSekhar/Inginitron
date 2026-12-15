from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ImportEdge:
    source: str
    target: str
    line: int
    kind: str = "import"


@dataclass
class CallEdge:
    source_file: str
    source_symbol: str
    target_name: str
    line: int
    resolved_target: str | None = None


@dataclass
class Symbol:
    name: str
    qualified_name: str
    kind: str
    file_path: str
    start_line: int
    end_line: int


@dataclass
class RepositoryAnalysis:
    root: str
    files_analyzed: list[str] = field(default_factory=list)
    imports: list[ImportEdge] = field(default_factory=list)
    calls: list[CallEdge] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "files_analyzed": self.files_analyzed,
            "imports": [asdict(item) for item in self.imports],
            "calls": [asdict(item) for item in self.calls],
            "symbols": [asdict(item) for item in self.symbols],
            "skipped_files": self.skipped_files,
            "errors": self.errors,
        }
