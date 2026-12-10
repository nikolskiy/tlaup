"""A TLA+ value as TLC printed it, on one line."""

from __future__ import annotations


def one_line(text: str) -> str:
    """``text`` with each line break and the indentation after it as one space, and spaces before a break dropped;
    nothing inside a string literal changes."""
    out: list[str] = []
    in_string = False
    i, n = 0, len(text)
    while i < n:
        char = text[i]
        if in_string:
            out.append(char)
            if char == "\\" and i + 1 < n:  # an escaped character, a quote among them, stays in the string
                out.append(text[i + 1])
                i += 1
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
            out.append(char)
        elif char in "\r\n":
            while out and out[-1] in " \t":
                out.pop()
            i += 1
            while i < n and text[i] in " \t\r\n":
                i += 1
            if out and i < n:  # no space at either end
                out.append(" ")
            continue
        else:
            out.append(char)
        i += 1
    return "".join(out)
