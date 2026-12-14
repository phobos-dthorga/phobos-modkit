"""The D'thorga welcome kit's generator (1.244.0; docs/welcome-kit.md): how a mod meets its players, worked out from what is
already written, so nobody writes it twice.

- news: a changelog as in-game news, one page per Workshop upload (or per version, for a mod with no upload history).
- features: a Workshop page's "What it does" list as a setup card's features.

Game-free: a game's renderer (games/<game>/welcome.py) turns these into the game's own files. Standard library and kit modules
only, so `bundle` can hand it to other modders as one file.
"""
