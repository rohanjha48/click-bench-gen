# Task: Reset `LazyFile._f` in `LazyFile.close()` (`src/click/utils.py`)

Fix a file-handle lifecycle bug in `LazyFile.close` (`src/click/utils.py`).

## Bug Behavior & Contract
- Previously, `LazyFile.close()` closed `self._f` while leaving `self._f` pointing at the closed stream object, so a subsequent `.open()` returned the closed stream (`ValueError: I/O operation on closed file`) and `repr(lf)` continued formatting the closed stream.
- In `LazyFile.close(self)`: close `self._f` when non-None, and when `self.name != "-"` reset `self._f = None` so future `.open()` calls cleanly reopen the file and `repr(lf)` renders `<unopened file ...>`.
