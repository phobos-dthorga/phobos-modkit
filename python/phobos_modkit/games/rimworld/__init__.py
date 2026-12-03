"""RimWorld (Ludeon Studios): its log layouts, installed-mod folders and default paths.

Facts here were read from the game's own output files and mods' published files, and are described in our words.
"""
from ...game_packages import module_folders

# The modules a plain kit came without, when their package is in (1.169.0; `games/packages.json`).
__path__.extend(one for one in module_folders("rimworld") if one not in __path__)
