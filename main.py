"""Compatibility launcher for the original root-level execution path."""
from web_intelligence.cli import main
if __name__ == "__main__":
    raise SystemExit(main())
