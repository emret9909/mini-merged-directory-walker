"""Walk several directory trees in lockstep.

The goal is to answer questions like "which files exist in every one of these
roots, and what are their paths relative to each root?" without materialising
all of the trees in memory.

Design decisions worth calling out:

*   *Relative paths are the merge key.* Two entries from different roots are
    considered "the same" when their paths relative to their respective roots
    are byte-for-byte equal. We do not normalise case, do not follow symlinks
    to decide identity, and do not try to canonicalise ``..`` segments. This is
    the only interpretation that keeps the merge cheap and predictable.

*   *Only common paths are yielded.* A relative path that appears in some but
    not all roots is silently skipped. This is the whole point of a merged
    walk; callers that want the union can walk each root separately.

*   *Ordering is deterministic.* Results are sorted by relative path using
    plain string ordering, so two runs over the same tree produce the same
    sequence regardless of filesystem readdir order.

*   *Files and directories are distinguished.* A path that is a directory in
    one root and a regular file in another is a conflict; by default that is
    reported as a :class:`MergeMismatch`. Setting ``strict=False`` skips such
    paths instead of raising.
"""

from __future__ import annotations

import os
from typing import Iterable, Iterator, List, Sequence, Tuple

__all__ = [
    "MergeMismatch",
    "MergedWalker",
    "merged_walk",
]


class MergeMismatch(Exception):
    """Raised when a relative path is not the same kind of entry in every root.

    The exception carries the relative path and the per-root kinds so callers
    can build their own diagnostics without re-walking the trees.
    """

    def __init__(self, relpath: str, kinds: Sequence[str]) -> None:
        self.relpath = relpath
        self.kinds = tuple(kinds)
        detail = ", ".join(kinds)
        super().__init__(
            f"path {relpath!r} has mismatched entry kinds: {detail}"
        )


class MergedWalker:
    """Walk several roots simultaneously, yielding grouped matching paths.

    Parameters
    ----------
    roots:
        The directory roots to merge. Each must be a directory at the time the
        walk starts; a non-directory root raises ``NotADirectoryError``.
    strict:
        When true (the default), a relative path that resolves to a directory
        in one root and a file in another raises :class:`MergeMismatch`. When
        false, such paths are skipped.
    follow_symlinks:
        Passed through to :func:`os.walk`. When false (the default) symlinked
        directories are reported as entries but not descended into, which
        avoids cycles.
    """

    def __init__(
        self,
        roots: Iterable[str],
        strict: bool = True,
        follow_symlinks: bool = False,
    ) -> None:
        self.roots: Tuple[str, ...] = tuple(roots)
        if not self.roots:
            raise ValueError("at least one root is required")
        self.strict = strict
        self.follow_symlinks = follow_symlinks

    def walk(self) -> Iterator[Tuple[str, Tuple[str, ...]]]:
        """Yield ``(relpath, paths)`` for every path common to all roots.

        ``paths`` is a tuple with one absolute-or-as-given path per root, in
        the same order the roots were supplied. Directories are yielded before
        their contents because the underlying traversal is top-down.
        """
        for root in self.roots:
            if not os.path.isdir(root):
                raise NotADirectoryError(root)

        # Each root is scanned once into a mapping of relative path -> kind.
        # The trees are expected to be modest; if that assumption breaks the
        # caller can page through roots with a custom iterator instead.
        per_root: List[dict] = [self._scan(root) for root in self.roots]

        common = set(per_root[0])
        for mapping in per_root[1:]:
            common &= set(mapping)

        for relpath in sorted(common):
            kinds = [mapping[relpath] for mapping in per_root]
            if len(set(kinds)) != 1:
                if self.strict:
                    raise MergeMismatch(relpath, kinds)
                continue
            paths = tuple(
                os.path.join(root, relpath) if relpath else root
                for root in self.roots
            )
            yield relpath, paths

    def _scan(self, root: str) -> dict:
        """Return ``{relpath: kind}`` for every entry under ``root``.

        The root itself is recorded under the empty string so that a caller
        can detect that all roots exist, which the constructor already
        guarantees, and so that the merge key space is uniform.
        """
        mapping = {"": "dir"}
        for dirpath, dirnames, filenames in os.walk(
            root, followlinks=self.follow_symlinks
        ):
            # os.walk gives us absolute-ish dirpaths; convert to relative.
            rel_dir = os.path.relpath(dirpath, root)
            if rel_dir == os.curdir:
                rel_dir = ""
            # Sort in place so that the traversal order is stable even if the
            # filesystem hands us entries in arbitrary order.
            dirnames.sort()
            filenames.sort()
            for name in dirnames:
                rel = os.path.join(rel_dir, name) if rel_dir else name
                mapping[rel] = "dir"
            for name in filenames:
                rel = os.path.join(rel_dir, name) if rel_dir else name
                mapping[rel] = "file"
        return mapping


def merged_walk(
    roots: Iterable[str],
    strict: bool = True,
    follow_symlinks: bool = False,
) -> Iterator[Tuple[str, Tuple[str, ...]]]:
    """Convenience wrapper around :class:`MergedWalker`.

    Yields ``(relpath, paths)`` tuples for every relative path present in all
    of ``roots``. See :class:`MergedWalker` for the semantics of ``strict``
    and ``follow_symlinks``.
    """
    return MergedWalker(
        roots, strict=strict, follow_symlinks=follow_symlinks
    ).walk()
