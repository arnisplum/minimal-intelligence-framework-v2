"""Project-scoped capability registry: global policy ∩ per-project denylist."""

from __future__ import annotations

from rules import CapabilityRegistry, default_capabilities
from memory.storage.tool_scope import load_disabled_capabilities


def capability_registry_for_project(project: str | None) -> CapabilityRegistry:
    """A registry where project-disabled families are forced off.

    Project cannot enable anything global policy turned off.
    """
    disabled = load_disabled_capabilities(project)
    reg = CapabilityRegistry()
    for family, enabled in default_capabilities.all_entries().items():
        reg.register(family, enabled=(enabled and family not in disabled))
    return reg
