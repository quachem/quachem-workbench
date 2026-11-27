"""The 3D editor's command language: structures, geometry, selections, commands, undo and redo,
the command log and the typed command line. The workbench service runs it for the browser
editor (api/editor.py), and `qcw edit` reaches it through the same API (spec section 4,
"Keyboard and commands in the 3D editor")."""
