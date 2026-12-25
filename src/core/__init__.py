import os

# Must be set before torch is loaded. Its allocator on Windows (mimalloc) otherwise keeps the memory of unloaded models:
# the app held 5.6 GB while idle. Measured 25 Dec 2026: 1.5 GB with these two, however often the models are loaded again.
os.environ.setdefault("MIMALLOC_PURGE_DELAY", "0")
os.environ.setdefault("MIMALLOC_ABANDONED_PAGE_PURGE", "1")
