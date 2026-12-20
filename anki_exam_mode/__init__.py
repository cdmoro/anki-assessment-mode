"""Register the add-on when loaded by Anki Desktop."""

import sys

if getattr(sys.modules.get('aqt'), 'mw', None) is not None:
    from .desktop import register

    register()
