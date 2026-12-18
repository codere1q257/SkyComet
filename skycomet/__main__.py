"""python -m skycomet [pencere|cli|sunucu|"görev"]"""
import sys


def main() -> None:
    args = sys.argv[1:]
    first = args[0].lower() if args else "pencere"
    if first in ("pencere", "ac", "aç", "gui"):
        from .cli import ensure_server
        from .config import load
        from .server import open_window
        port = load()["port"]
        ensure_server(port)
        open_window(port)
    elif first in ("sunucu", "server"):
        from .server import serve
        serve(open_browser=False)
    elif first in ("cli", "terminal"):
        from .cli import main as cli
        cli([])
    elif first in ("-v", "--version", "surum"):
        from . import __version__
        print(__version__)
    else:
        from .cli import main as cli
        cli(args)


if __name__ == "__main__":
    main()
