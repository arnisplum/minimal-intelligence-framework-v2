# rules.py — System Rules

File: `backend/rules.py`

---

### SystemRules (dataclass)

- IN: defaults loaded from policy.json via PolicyRules
- DOES: holds invariant rules — no fabricated results, max retries, max plan steps, no uncontrolled loops, require reason
- OUT: read by constraint layer to enforce boundaries
- ROLE: defines R (rules) in the formula
- FAIL: cannot instantiate if policy.json is missing (policy_loader fails at import)

---

### PermissionPolicy (dataclass)

- IN: defaults loaded from policy.json via PolicyPermissions
- DOES: holds which capabilities need approval, which just inform, and which modes are blocked
- OUT: read by constraint layer to determine approval requirements
- ROLE: defines P (permissions) in the formula
- FAIL: same — policy_loader dependency

---

### CapabilityRegistry

- IN: populated from policy.json capabilities at module load
- DOES: maintains a map of capability families to enabled/disabled status
- OUT: is_available(family) → bool; enabled_families() → list
- ROLE: defines A (available actions) in the formula
- FAIL: unknown families return false (not available)
