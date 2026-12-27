"""Source-specific parsers. Add one file here per source that needs custom handling, decorate the function with
@parser("name"), import it below, then set "parser": "name" in data/sources.json. See docs/SOURCES.md."""
PARSERS={}
def parser(name):
    def deco(f):PARSERS[name]=f;return f
    return deco
from . import codeforces  # noqa: E402,F401  (importing registers the parser)
