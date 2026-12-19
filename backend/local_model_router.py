"""Pure, conservative selection of an already-installed local Ollama model.

This module deliberately performs no discovery, networking, inference, or cloud
fallback. Callers must pass a fresh installed-tag snapshot and measured free RAM.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


GIB = 1024**3
DEFAULT_RESERVED_RAM_BYTES = 2 * GIB
SUPPORTED_CHAT_CAPABILITIES = frozenset({"completion", "tools", "vision"})


@dataclass(frozen=True)
class LocalModelSelection:
    """The selected installed tag and the budget estimate used to admit it."""

    model: str
    estimated_ram_bytes: int
    preferred: bool


def _chat_capable(tag: Mapping[str, object]) -> bool:
    """Reject declared malformed or non-chat tags; accept legacy omitted metadata."""
    if "capabilities" not in tag:
        # Older Ollama tag responses did not include capabilities.
        return True
    capabilities = tag.get("capabilities")
    if not isinstance(capabilities, list) or not all(
        isinstance(value, str) for value in capabilities
    ):
        return False
    return any(value.casefold() in SUPPORTED_CHAT_CAPABILITIES for value in capabilities)


def _model_size_bytes(tag: Mapping[str, object]) -> int | None:
    # Ollama's /api/tags `size` is the local model blob size in bytes. Do not
    # guess RAM eligibility from a model name when this measurement is absent.
    value = tag.get("size")
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _estimate_ram_bytes(size_bytes: int, reserved_ram_bytes: int) -> int:
    # Allow 50% overhead over the quantized local blob for runtime/context
    # memory, then keep an additional fixed reserve for Vaikunth and Windows.
    return (size_bytes * 3 + 1) // 2 + reserved_ram_bytes


def _preferred_tag(preferred_model: str, names: set[str]) -> str | None:
    preferred = preferred_model.strip().casefold()
    if not preferred:
        return None
    if preferred in names:
        return preferred
    if ":" not in preferred and f"{preferred}:latest" in names:
        return f"{preferred}:latest"
    return None


def select_local_model(
    installed_models: Iterable[Mapping[str, object]],
    *,
    free_ram_bytes: int,
    preferred_model: str = "",
    reserved_ram_bytes: int = DEFAULT_RESERVED_RAM_BYTES,
) -> LocalModelSelection | None:
    """Choose one installed chat model that fits a conservative RAM estimate.

    The preferred installed model wins when it passes capability and resource
    checks. Otherwise, choose the first eligible installed model by tag name.
    Auto selection intentionally does not inspect prompt text or rank model
    quality; the user can pin a model manually when they want a specific one.

    A model is eligible only when its Ollama `size` is known and
    ``ceil(size * 1.5) + reserved_ram_bytes <= free_ram_bytes``. Unknown or
    malformed model metadata is skipped. Returns ``None`` when no candidate can
    be selected. This helper has no network or provider side effects.
    """
    if (
        isinstance(free_ram_bytes, bool)
        or not isinstance(free_ram_bytes, int)
        or free_ram_bytes < 0
        or isinstance(reserved_ram_bytes, bool)
        or not isinstance(reserved_ram_bytes, int)
        or reserved_ram_bytes < 0
    ):
        return None

    # Normalize and de-duplicate tags case-insensitively. In case a malformed
    # response repeats a name, choose the smaller reported blob deterministically.
    try:
        model_items = iter(installed_models)
    except TypeError:
        return None

    tags: dict[str, tuple[str, int]] = {}
    for item in model_items:
        if not isinstance(item, Mapping) or not _chat_capable(item):
            continue
        name = item.get("name") or item.get("model")
        size = _model_size_bytes(item)
        if not isinstance(name, str) or not name.strip() or size is None:
            continue
        display_name = name.strip()
        normalized_name = display_name.casefold()
        existing = tags.get(normalized_name)
        if existing is None or size < existing[1]:
            tags[normalized_name] = (display_name, size)

    eligible: list[tuple[str, str, int, int]] = []
    for normalized_name, (display_name, size) in tags.items():
        estimate = _estimate_ram_bytes(size, reserved_ram_bytes)
        if estimate <= free_ram_bytes:
            eligible.append((normalized_name, display_name, size, estimate))
    if not eligible:
        return None

    preferred = _preferred_tag(preferred_model, {row[0] for row in eligible})
    if preferred is not None:
        row = next(candidate for candidate in eligible if candidate[0] == preferred)
        return LocalModelSelection(row[1], row[3], True)

    # Tag order from the provider is not part of the selection contract.
    eligible.sort(key=lambda row: row[0])
    selected = eligible[0]
    return LocalModelSelection(selected[1], selected[3], False)
