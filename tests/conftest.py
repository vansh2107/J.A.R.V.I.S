"""Shared pytest configuration for the J.A.R.V.I.S test suite.

The project is a flat set of top-level modules rather than an installed
package, so the repository root has to be on `sys.path` for the tests to
import `event_bus`, `config`, and the `core.*` modules.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
