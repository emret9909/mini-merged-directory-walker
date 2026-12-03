"""Merged directory walking utilities.

See :mod:`mini_merged_directory_walker.core` for the implementation and the
README for the design decisions.
"""

from .core import (
    MergeMismatch,
    MergedWalker,
    merged_walk,
)

__all__ = [
    "MergeMismatch",
    "MergedWalker",
    "merged_walk",
]
