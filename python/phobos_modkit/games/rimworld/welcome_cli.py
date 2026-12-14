"""rimworld-welcome: your mod's in-game news from its changelog, and its setup card's features from its Workshop page, as D'thorga
Framework's Defs (1.244.0; docs/welcome-kit.md). The command lives in welcome_tool.py, which bundles/dthorga-welcome.py makes into
one file for modders without the kit; this module adds only its manifest, which a bundled file cannot carry.
"""
from __future__ import annotations

from ...manifest import WRITES
from .welcome_tool import EXIT_OK, EXIT_REFUSED, EXIT_STALE, EXIT_USAGE, _parser, build, main  # noqa: F401

MANIFEST = {"game": "rimworld", "parser": _parser, "effect": WRITES,
            "reports": {"news": {"effect": WRITES, "when": "without --check",
                                 "question": "What in-game news would my changelog give, as D'thorga Framework's Defs?",
                                 "note": "writes the one XML file named by --out"},
                        "features": {"effect": WRITES, "when": "without --check",
                                     "question": "What setup card features would my Workshop page's What it does list give?",
                                     "note": "writes the one XML file named by --out"}}}
