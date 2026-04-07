"""
Obsidian vault integration — AP's personal knowledge store.

Submodules register their own tools via @register_tool.
Importing this package triggers all registrations.
"""

from tools.obsidian import vault    # noqa: F401
from tools.obsidian import tasks    # noqa: F401
from tools.obsidian import lists    # noqa: F401
from tools.obsidian import notes    # noqa: F401
from tools.obsidian import calendar  # noqa: F401
