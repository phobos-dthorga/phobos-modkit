"""python KIT/python <command> [options]: the kit by its folder alone, from any other folder (1.381.0). A start-up hook is written so: one plain
command that every shell reads alike, where `cd ... && ... || true` is an error in PowerShell, which other agent programs run hooks with."""
import sys

from phobos_modkit.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
