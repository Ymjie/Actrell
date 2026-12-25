"""Keep row-scoped validation failures tied to their input index."""

from contextlib import contextmanager

from .errors import InvalidRequest, InvalidState, KernelError


@contextmanager
def row_errors(action, index):
    try:
        yield
    except KernelError as error:
        error.index = index
        raise
    except (OSError, ValueError) as error:
        raise InvalidState(str(error), action=action, index=index) from error


def normalize_rows(work, action, rows, normalize):
    normalized = []
    for index, row in enumerate(rows):
        try:
            normalized.append(normalize(work, action, row))
        except KernelError as error:
            error.index = index
            raise
        except (OSError, RuntimeError, ValueError) as error:
            raise InvalidRequest(str(error), action=action, index=index) from error
    return normalized
