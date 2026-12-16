"""Compatibility wrapper for the packaged crawler module."""
from web_intelligence.crawler import *
from web_intelligence.config import SOURCE_URLS as URLS
__all__ = ["CrawlBatch", "CrawlError", "RateLimitError", "crawl", "get_data", "URLS"]
