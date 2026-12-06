"""Agent workflow that turns a problem description, its sources or a MIPLIB instance into a validated instance generator."""

from .version import release as _release

__version__ = _release()["version"]  # version.json at the root of the repository
