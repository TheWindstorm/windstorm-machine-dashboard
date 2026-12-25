"""Where this tool's version number stands in its code, read one way by every test that reads it (G2.12, G14.9, G10.11)."""
import re

SHAPE = r"[0-9]+(?:\.[0-9]+){2}"
LINES = {"scripts/dashboard.py": r'^VERSION = "([^"]+)"', "hooks/register.tsx": r"^const VERSION = '([^']+)'"}


def found(rel, text):
    """The match whose group 1 is the version's value in this file's text, or None where its line is not there."""
    return re.search(LINES[rel], text, re.M)
