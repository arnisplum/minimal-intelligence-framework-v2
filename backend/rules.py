"""
System Rules — hard boundaries the Constraint layer enforces.

These are declarative policy objects loaded from policy.json.
No governance defaults are defined in this file.
The Constraint layer reads them; the Rules module only structures them.

Categories:
    R = Rules          — what the system must / must not do
    P = Permissions    — what requires user approval
    A = Available      — which capabilities exist and are enabled

All values originate from policy.json via policy_loader.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from policy_loader import PolicyCapabilities, PolicyPermissions, PolicyRules


@dataclass(frozen=True)
class SystemRules:
    """R — invariant rules that apply to every request.
    Defaults sourced from policy.json (see policy_loader.PolicyRules)."""

    no_fabricated_tool_results: bool = PolicyRules.no_fabricated_tool_results
    max_tool_retries: int = PolicyRules.max_tool_retries
    max_plan_steps: int = PolicyRules.max_plan_steps
    allow_uncontrolled_loops: bool = PolicyRules.allow_uncontrolled_loops
    require_reason_in_output: bool = PolicyRules.require_reason_in_output


@dataclass(frozen=True)
class PermissionPolicy:
    """P — which actions need user approval and at what level.
    Defaults sourced from policy.json (see policy_loader.PolicyPermissions)."""

    approval_required: frozenset[str] = field(
        default_factory=lambda: PolicyPermissions.approval_required
    )
    inform_after: frozenset[str] = field(
        default_factory=lambda: PolicyPermissions.inform_after
    )
    session_grant: frozenset[str] = field(
        default_factory=lambda: PolicyPermissions.session_grant
    )
    blocked_modes: frozenset[str] = field(
        default_factory=lambda: PolicyPermissions.blocked_modes
    )
    agent_mode_required: frozenset[str] = field(
        default_factory=lambda: PolicyPermissions.agent_mode_required
    )


@dataclass
class CapabilityRegistry:
    """
    A — available capabilities.
    Each entry maps a capability family to whether it is currently enabled.
    Initialized from policy.json at startup.
    """

    _capabilities: dict[str, bool] = field(default_factory=dict)

    def register(self, family: str, enabled: bool = True) -> None:
        self._capabilities[family] = enabled

    def is_available(self, family: str) -> bool:
        return self._capabilities.get(family, False)

    def enabled_families(self) -> list[str]:
        return [f for f, on in self._capabilities.items() if on]

    def all_families(self) -> list[str]:
        return list(self._capabilities)

    def all_entries(self) -> dict[str, bool]:
        """Mirror PolicyCapabilities.all_entries() for agent-mode constraint checks."""
        return dict(self._capabilities)


# ---------------------------------------------------------------------------
# Default singletons — populated from policy.json, not inline values
# ---------------------------------------------------------------------------

default_rules = SystemRules()
default_permissions = PermissionPolicy()

default_capabilities = CapabilityRegistry()
for _family, _enabled in PolicyCapabilities.all_entries().items():
    default_capabilities.register(_family, enabled=_enabled)
