"""The kit's knowledge in an editor: a language server any LSP editor starts (`lsp serve`), and the two small files D'thorga
Companion reads to follow the editor and to open what the editor asks (`docs/editors.md`).

Two layers. `knowledge` works out every answer with the standard library only, so it is tested everywhere; `server` is the thin
part that speaks the Language Server Protocol through pygls, the one library the kit's Python takes from outside the standard
library (the owner's choice by card, 5 Dec 2026). `companion` writes the files. Game-free: a game enters through its tables
(`data-names.json`, `editor.json`, `words.json`).
"""
