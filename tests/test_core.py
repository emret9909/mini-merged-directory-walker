"""Tests for mini_merged_directory_walker.core.

These tests build real directory trees under a TemporaryDirectory and assert
on the exact tuples produced by the walker. No timing, no sleeping, no
network, no third-party imports.
"""

import os
import tempfile
import unittest

from mini_merged_directory_walker import (
    MergeMismatch,
    MergedWalker,
    merged_walk,
)


class TreeBuilder:
    """Small helper that materialises a nested tree from a flat spec.

    ``spec`` maps relative paths to either ``None`` (a file) or a dict of
    children. Keeping the spec flat-ish keeps the tests readable.
    """

    def __init__(self, root):
        self.root = root

    def write(self, relpath, content=b""):
        full = os.path.join(self.root, relpath)
        os.makedirs(os.path.dirname(full) or self.root, exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(content)

    def mkdir(self, relpath):
        os.makedirs(os.path.join(self.root, relpath), exist_ok=True)


def make_tree(root, files=(), dirs=()):
    builder = TreeBuilder(root)
    for relpath in dirs:
        builder.mkdir(relpath)
    for relpath in files:
        builder.write(relpath, b"x")


class MergedWalkerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = self._tmp.name

    def root(self, name):
        path = os.path.join(self.base, name)
        os.makedirs(path, exist_ok=True)
        return path

    def test_empty_roots_raises(self):
        with self.assertRaises(ValueError):
            MergedWalker([])

    def test_missing_root_raises(self):
        a = self.root("a")
        missing = os.path.join(self.base, "nope")
        walker = MergedWalker([a, missing])
        with self.assertRaises(NotADirectoryError):
            list(walker.walk())

    def test_root_must_be_directory(self):
        a = self.root("a")
        f = os.path.join(self.base, "file.txt")
        with open(f, "wb") as fh:
            fh.write(b"x")
        walker = MergedWalker([a, f])
        with self.assertRaises(NotADirectoryError):
            list(walker.walk())

    def test_single_root_yields_all_entries(self):
        a = self.root("a")
        make_tree(a, files=["one.txt", "sub/two.txt"], dirs=["sub"])
        results = list(merged_walk([a]))
        relpaths = [rel for rel, _ in results]
        self.assertEqual(relpaths, ["", "one.txt", "sub", "sub/two.txt"])
        for rel, paths in results:
            self.assertEqual(len(paths), 1)
            self.assertEqual(paths[0], os.path.join(a, rel) if rel else a)

    def test_only_common_paths_are_yielded(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["shared.txt", "only_a.txt"], dirs=["shared_dir"])
        make_tree(b, files=["shared.txt", "only_b.txt"], dirs=["shared_dir"])
        results = list(merged_walk([a, b]))
        relpaths = [rel for rel, _ in results]
        self.assertEqual(relpaths, ["", "shared.txt", "shared_dir"])

    def test_paths_are_grouped_in_root_order(self):
        a = self.root("a")
        b = self.root("b")
        c = self.root("c")
        make_tree(a, files=["f.txt"])
        make_tree(b, files=["f.txt"])
        make_tree(c, files=["f.txt"])
        results = dict(merged_walk([a, b, c]))
        self.assertEqual(
            results["f.txt"],
            (os.path.join(a, "f.txt"),
             os.path.join(b, "f.txt"),
             os.path.join(c, "f.txt")),
        )

    def test_deterministic_ordering(self):
        a = self.root("a")
        b = self.root("b")
        names = ["zeta.txt", "alpha.txt", "mid.txt", "Beta.txt"]
        make_tree(a, files=names)
        make_tree(b, files=names)
        first = [rel for rel, _ in merged_walk([a, b])]
        second = [rel for rel, _ in merged_walk([a, b])]
        self.assertEqual(first, second)
        # Plain string ordering: uppercase sorts before lowercase.
        self.assertEqual(
            first,
            ["", "Beta.txt", "alpha.txt", "mid.txt", "zeta.txt"],
        )

    def test_nested_common_path(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["x/y/z.txt"], dirs=["x", "x/y"])
        make_tree(b, files=["x/y/z.txt"], dirs=["x", "x/y"])
        results = dict(merged_walk([a, b]))
        self.assertIn("x", results)
        self.assertIn("x/y", results)
        self.assertIn("x/y/z.txt", results)
        self.assertEqual(
            results["x/y/z.txt"],
            (os.path.join(a, "x/y/z.txt"), os.path.join(b, "x/y/z.txt")),
        )

    def test_kind_mismatch_raises_by_default(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["thing"])
        make_tree(b, dirs=["thing"])
        with self.assertRaises(MergeMismatch) as ctx:
            list(merged_walk([a, b]))
        self.assertEqual(ctx.exception.relpath, "thing")
        self.assertEqual(ctx.exception.kinds, ("file", "dir"))

    def test_kind_mismatch_skipped_when_not_strict(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["thing", "keep.txt"])
        make_tree(b, dirs=["thing"])
        make_tree(b, files=["keep.txt"])
        results = list(merged_walk([a, b], strict=False))
        relpaths = [rel for rel, _ in results]
        self.assertNotIn("thing", relpaths)
        self.assertIn("keep.txt", relpaths)

    def test_empty_root_yields_itself(self):
        a = self.root("a")
        b = self.root("b")
        results = list(merged_walk([a, b]))
        self.assertEqual(results, [("", (a, b))])

    def test_no_common_paths_besides_root(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["a.txt"])
        make_tree(b, files=["b.txt"])
        results = list(merged_walk([a, b]))
        self.assertEqual(results, [("", (a, b))])

    def test_walker_is_reusable(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["f.txt"])
        make_tree(b, files=["f.txt"])
        walker = MergedWalker([a, b])
        first = list(walker.walk())
        second = list(walker.walk())
        self.assertEqual(first, second)

    def test_accepts_any_iterable_of_roots(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["f.txt"])
        make_tree(b, files=["f.txt"])
        # A generator is consumed exactly once by the constructor.
        results = list(merged_walk(iter([a, b])))
        self.assertEqual(len(results), 2)

    def test_relative_root_paths_are_preserved(self):
        a = self.root("a")
        b = self.root("b")
        make_tree(a, files=["f.txt"])
        make_tree(b, files=["f.txt"])
        # Use relative paths from the current directory to make sure we do not
        # accidentally absolutise anything.
        old = os.getcwd()
        os.chdir(self.base)
        try:
            results = dict(merged_walk(["a", "b"]))
            self.assertEqual(
                results["f.txt"],
                (os.path.join("a", "f.txt"), os.path.join("b", "f.txt")),
            )
        finally:
            os.chdir(old)


if __name__ == "__main__":
    unittest.main()
