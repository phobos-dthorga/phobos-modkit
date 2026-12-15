"""The in-game guide's reader (1.265.0; docs/guide.md): a repository's player guide, written once in Markdown, read into pages,
sections and blocks that a game's renderer (games/<game>/guide.py) turns into the game's own files, so the guide in the game is
the guide on the web, never a second copy.

- pages: the guide folder's pages, each owned by the mod its index table names, with the things each covers.

Game-free, standard library and kit modules only. A repository opts in with config/guide.json.
"""
