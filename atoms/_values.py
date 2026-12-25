"""Shared text checks for business definitions."""


def text(value):
    if not value.strip():
        raise ValueError("expected nonempty text")
    return value.strip()


def distinct(values):
    items = [text(value) for value in values or []]
    if len(set(items)) != len(items):
        raise ValueError("duplicate entries")
    return items
