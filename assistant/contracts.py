"""Shared data only. No device initialization at import time."""
from dataclasses import dataclass, field
from threading import Event
from typing import Any

Step = dict[str, Any]
Plan = dict[str, list[Step]]


@dataclass(frozen=True)
class Target:
    hwnd: int
    pid: int
    app: str


@dataclass
class Context:
    request_id: str
    source: str
    active: Target | None = None
    last: Target | None = None
    stop: Event = field(default_factory=Event)
    record: Any = None
    pinned: dict[str, Target] = field(default_factory=dict)
    download: tuple | None = None
    arranging: bool = False
    changes: dict[Target, tuple] = field(default_factory=dict)
    undo: dict[Target, tuple] = field(default_factory=dict)


@dataclass
class Decision:
    kind: str
    plan: Plan | None = None
    message: str = ""
    options: tuple[str, ...] = ()


@dataclass
class Result:
    status: str
    message: str
    target: Target | None = None
    opened: tuple[Target, ...] = ()
