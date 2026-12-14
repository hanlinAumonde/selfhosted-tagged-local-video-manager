from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from src.config import HandlerConfig, Settings


@dataclass(frozen=True)
class HandlerBuildSpec:
    """Everything a handler may need in order to build itself.

    Handlers draw on different things -- the local one wants the process-wide
    ``ROOT_PATH``, an object-storage one wants its own per-mount credentials --
    so the factory hands each of them the same envelope instead of knowing a
    constructor signature per type.
    """

    category: str
    pseudo_paths: dict[str, str]
    config: HandlerConfig
    settings: Settings