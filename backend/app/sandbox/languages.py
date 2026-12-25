"""How each supported language is run. A language is just a source file name and a command line."""

from __future__ import annotations

import shutil
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    key: str
    label: str
    filename: str
    command: tuple[str, ...]      # {file} is replaced by the source file name
    address_space_extra_mb: int   # virtual memory on top of the problem's memory limit (interpreter overhead)
    heap_flag: tuple[str, ...] = ()
    fixed_address_space_mb: int = 0   # V8 reserves ~1 GB of address space up front, so Node gets a fixed ceiling

    def address_space(self, memory_mb: int) -> int:
        return self.fixed_address_space_mb or memory_mb + self.address_space_extra_mb

    def argv(self, memory_mb: int) -> list[str]:
        exe = shutil.which(self.command[0]) or self.command[0]
        heap = [f.format(mb=memory_mb) for f in self.heap_flag]
        return [exe, *heap, *[a.format(file=self.filename) for a in self.command[1:]]]


LANGUAGES: dict[str, Language] = {
    # -I: isolated mode (ignores PYTHON* environment variables and the user's site-packages), -S: no site import
    "python": Language("python", "Python 3", "main.py", ("python3", "-I", "-S", "-B", "{file}"),
                       address_space_extra_mb=64),
    # Node needs ~1 GB of *virtual* address space just to start; its real heap is capped by --max-old-space-size
    "javascript": Language("javascript", "JavaScript (Node.js)", "main.js", ("node", "{file}"),
                           address_space_extra_mb=0, fixed_address_space_mb=2048, heap_flag=("--max-old-space-size={mb}", "--stack-size=4000")),
}


def get(key: str) -> Language:
    if key not in LANGUAGES:
        raise ValueError(f"Unsupported language {key!r}. Choose one of: {', '.join(LANGUAGES)}")
    return LANGUAGES[key]
