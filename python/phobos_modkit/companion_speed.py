"""Where D'thorga Companion keeps the timings of its own pages, and when Clean up may take them (1.311.0; phobos-rimworld's slice
sp-s1.2, docs/development/companion-speed.md SP1 and G11).

The Companion writes one Phobos Scope capture for each page it opens, in FOLDER/<its version>/, inside the folder the setting names,
else inside the tools' cache. This module only says where: the Companion's `page_times.rs` writes them, and Phobos Scope's own
library reads them. What each version's openings came to is kept in the Companion's own folder, so it outlives them here.
"""
from __future__ import annotations

SETTING = ("companionSpeedPath", "PHOBOS_COMPANION_SPEED")
FOLDER = "companion-speed"

CACHE_POLICY = {"folder": FOLDER, "setting": SETTING,
                "aged": "timings of the Companion's own pages in a version not used for {days} days; what they came to stays in the "
                        "Companion's own folder"}
