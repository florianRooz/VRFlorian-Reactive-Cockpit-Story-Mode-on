#!/usr/bin/env python3
# Legacy command entry point; imports of 'platform' must get the stdlib module.
if __name__ == "__main__":
    from rc_platform import main
    raise SystemExit(main())
else:
    import importlib.util as _util
    import os as _os
    import sys as _sys
    _path = _os.path.join(_os.path.dirname(_os.__file__), "platform.py")
    _spec = _util.spec_from_file_location(__name__, _path)
    _module = _util.module_from_spec(_spec)
    _sys.modules[__name__] = _module
    _spec.loader.exec_module(_module)
    globals().update(vars(_module))
