"""dthorga-welcome: your RimWorld mod's in-game news from its changelog, and its setup card's features from its Workshop page, as
D'thorga Framework's Defs: the welcome kit's rimworld-welcome command as one file (phobos-modkit 1.244.0; docs/welcome-kit.md).

    python dthorga-welcome.py news --changelog CHANGELOG.md --prefix MyMod_News --out Defs/MyModNews.xml
    python dthorga-welcome.py features --page workshop.bbcode --prefix MyMod_Features --out Defs/MyModFeatures.xml

Made by phobos-modkit's bundle (python -m phobos_modkit bundle bundles/dthorga-welcome.py --out dthorga-welcome.py); needs
Python 3.10 or newer and nothing else. MIT, as the kit is.
"""
import sys

if "phobos_modkit" not in sys.modules:
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from phobos_modkit.games.rimworld.welcome_tool import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
