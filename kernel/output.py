"""Prevent callback output from corrupting structured responses."""

import sys
from contextlib import contextmanager
from io import StringIO
from threading import Lock, get_ident


class _DriverOutput:
    """Route concurrent driver writes independently while other threads keep their stream."""

    lock = Lock()

    def __init__(self, stream):
        self.stream = stream
        self.captures = {}

    def __getattr__(self, name):
        return getattr(self.captures.get(get_ident(), self.stream), name)


@contextmanager
def structured_output():
    thread = get_ident()
    output = StringIO()
    with _DriverOutput.lock:
        if not isinstance(sys.stdout, _DriverOutput):
            sys.stdout = _DriverOutput(sys.stdout)
        router = sys.stdout
        previous = router.captures.get(thread)
        router.captures[thread] = output
    try:
        yield
        if output.tell():
            raise ValueError("return structured results instead of printing")
    finally:
        with _DriverOutput.lock:
            if previous is None:
                del router.captures[thread]
            else:
                router.captures[thread] = previous
            if not router.captures and sys.stdout is router:
                sys.stdout = router.stream
