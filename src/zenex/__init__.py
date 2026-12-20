"""ZENEX AGENT — unified autonomous Windows AI agent integrating OpenJarvis and OpenUltron."""

from __future__ import annotations

__version__ = "1.0.0"

UPSTREAM_VERSIONS = {
    "openjarvis": {
        "repo": "https://github.com/open-jarvis/OpenJarvis",
        "commit": "fc8b114",
        "license": "Apache-2.0",
    },
    "openultron": {
        "repo": "https://github.com/codeWithNitish01/OpenUltron",
        "commit": "3fd7ad9",
        "license": "Apache-2.0",
    },
}

DEFAULT_RAM_BUDGET_MB = 8192  # 8 GB total target across all agent processes
DEFAULT_RAM_WARN_MB = 6656  # 6.5 GB warning threshold
DEFAULT_RAM_HARD_MB = 7680  # 7.5 GB hard guard against loading new local models
