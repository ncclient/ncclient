"""Deprecation helpers (private)."""
import functools
import os
import sys
import warnings

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__)) + os.sep


def warn_deprecated(message):
    """Emit a DeprecationWarning attributed to the first caller outside ncclient.

    Entry points such as ``manager.connect_ssh()`` forward to the transport, so a
    fixed ``stacklevel`` would point into ncclient rather than at the user's code.
    """
    frame = sys._getframe(1)
    stacklevel = 2
    while frame is not None and os.path.abspath(frame.f_code.co_filename).startswith(_PACKAGE_DIR):
        frame = frame.f_back
        stacklevel += 1
    warnings.warn(message, DeprecationWarning, stacklevel=stacklevel)


def positional_limit(max_positional):
    """Deprecate passing more than *max_positional* positional arguments (besides
    ``self``) to the decorated method. Those parameters become keyword-only in 1.0.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            if len(args) > max_positional:
                warn_deprecated(
                    "Passing arguments to %s() positionally after the first %d is deprecated "
                    "and will raise TypeError in ncclient 1.0; pass them by keyword."
                    % (func.__qualname__, max_positional))
            return func(self, *args, **kwargs)
        return wrapper
    return decorator
