"""Compatibility wrapper for packaged parsers."""
from web_intelligence.parsers import *
from web_intelligence.parsers import PARSERS, parse_spiegel, parse_yahoo_finance
__all__ = ["PARSERS", "parse_spiegel", "parse_yahoo_finance"]
