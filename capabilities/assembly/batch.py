"""Preserve row locations for validation and execution failures."""

from contextlib import contextmanager

from ...kernel.errors import InvalidRequest, InvalidState, KernelError


@contextmanager
def row_errors(action, index):
    try:
        yield
    except KernelError as error:
        error.index = index
        raise
    except (OSError, ValueError) as error:
        raise InvalidState(str(error), action=action, index=index) from error


def normalize_rows(work_item, action, raw_rows, normalize):
    rows = []
    for index, raw in enumerate(raw_rows):
        try:
            rows.append(normalize(work_item, action, raw))
        except KernelError as error:
            error.index = index
            raise
        except (OSError, RuntimeError, ValueError) as error:
            raise InvalidRequest(str(error), action=action, index=index, field="path") from error
    return rows
