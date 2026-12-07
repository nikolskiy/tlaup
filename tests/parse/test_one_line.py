"""Folding a value TLC wrapped onto one line."""

from __future__ import annotations

import pytest

from tlaup_parse.one_line import one_line


@pytest.mark.parametrize(
    ("text", "folded"),
    [
        ("<<1, 2>>", "<<1, 2>>"),
        ('<< [ op |-> "add",\n     key |-> 1 ] >>', '<< [ op |-> "add", key |-> 1 ] >>'),
        ("[a |->   \n    1]", "[a |-> 1]"),
        ("{1,\r\n 2}", "{1, 2}"),
        ('"a\\"\n b"', '"a\\"\n b"'),  # a line break inside a string is the string's
        ('"x\\\\"\n  y', '"x\\\\" y'),  # an escaped backslash ends before the quote, which closes the string
        ("\n  1\n", "1"),
        ("", ""),
    ],
)
def test_one_line(text: str, folded: str) -> None:
    assert one_line(text) == folded
