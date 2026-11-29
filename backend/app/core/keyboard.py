"""Keys for the optional keyboard test, as physical KeyboardEvent.code values.

Excluded on purpose: function, Fn, media and power keys and left/right Cmd/Alt/Ctrl,
which the OS or browser can intercept, so a missing event would prove nothing.
"""

KEY_ROWS: list[list[tuple[str, str]]] = [
    [("Backquote", "`")]
    + [(f"Digit{d}", d) for d in "1234567890"]
    + [("Minus", "-"), ("Equal", "="), ("Backspace", "Backspace")],
    [("Tab", "Tab")]
    + [(f"Key{c}", c) for c in "QWERTYUIOP"]
    + [("BracketLeft", "["), ("BracketRight", "]"), ("Backslash", "\\")],
    [(f"Key{c}", c) for c in "ASDFGHJKL"]
    + [("Semicolon", ";"), ("Quote", "'"), ("Enter", "Enter")],
    [("ShiftLeft", "L Shift")]
    + [(f"Key{c}", c) for c in "ZXCVBNM"]
    + [("Comma", ","), ("Period", "."), ("Slash", "/"), ("ShiftRight", "R Shift")],
    [
        ("Space", "Space"),
        ("ArrowLeft", "←"),
        ("ArrowUp", "↑"),
        ("ArrowDown", "↓"),
        ("ArrowRight", "→"),
    ],
]

EXPECTED_CODES: list[str] = [code for row in KEY_ROWS for code, _ in row]
