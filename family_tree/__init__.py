"""Family Tree Explorer: an interactive Tree / Timeline / Map explorer for GEDCOM files."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version('family-tree-explorer')
except PackageNotFoundError:           # running from a source checkout that is not installed
    __version__ = '0.0.0+local'

__all__ = ['__version__']
