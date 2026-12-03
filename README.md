# mini-merged-directory-walker

Walk several directory trees at once and yield the paths that are present in
all of them, grouped per root.

```python
import os
import tempfile

from mini_merged_directory_walker import merged_walk

with tempfile.TemporaryDirectory() as base:
    tree_a = os.path.join(base, "tree_a")
    tree_b = os.path.join(base, "tree_b")
    os.makedirs(os.path.join(tree_a, "sub"))
    os.makedirs(os.path.join(tree_b, "sub"))
    open(os.path.join(tree_a, "shared.txt"), "w").close()
    open(os.path.join(tree_b, "shared.txt"), "w").close()

    for relpath, paths in merged_walk([tree_a, tree_b]):
        print(relpath, paths)
# '' (tree_a, tree_b)
# 'shared.txt' (tree_a/shared.txt, tree_b/shared.txt)
# 'sub' (tree_a/sub, tree_b/sub)
```

`relpath` is the path relative to each root (the empty string is the root
itself). `paths` is a tuple with one path per root, in the order the roots were
given.

## Why this exists

The usual pattern for comparing directory trees is to walk each one into a
dictionary and then intersect the keys. That works, but it hides the merge
rule: which paths count as "the same"? This library commits to one answer —
two entries match when their paths relative to their respective roots are
byte-for-byte equal — and exposes the result as a lazy iterator over the
intersection, sorted by relative path.

The trade-off is that the merge key is the raw relative path. `./a.txt` and
`a.txt` are different keys, `A.txt` and `a.txt` are different keys, and a
symlink is treated as whatever `os.walk` reports it as. If you need
canonicalisation, do it before calling the walker; keeping the merge rule
simple is what makes the ordering and the conflict reporting predictable.

## API

- `merged_walk(roots, strict=True, follow_symlinks=False)` — generator of
  `(relpath, paths)` tuples.
- `MergedWalker(roots, strict=True, follow_symlinks=False)` — the class behind
  it, with a `walk()` method that can be called more than once.
- `MergeMismatch` — raised when a relative path is a directory in one root and
  a regular file in another. The exception carries `relpath` and `kinds`
  (one kind per root, `"dir"` or `"file"`).

Passing an empty iterable of roots raises `ValueError`. Passing a root that is
missing or is not a directory raises `NotADirectoryError` when the walk
starts.

## The awkward edge

The merge key is the relative path, so a path that is a directory in one root
and a file in another is a genuine conflict. By default the walker raises
`MergeMismatch` at the first such path; because results are sorted, that is
the lexicographically smallest conflicting path, not the first one the
filesystem happened to hand back. If you would rather skip conflicts and keep
going, pass `strict=False`.

Symlinked directories are reported as entries but not descended into by
default, matching `os.walk(followlinks=False)`. Set `follow_symlinks=True` if
you want the walker to follow them, and be aware that cyclic links will then
make the walk non-terminating.

## Tests

```
PYTHONPATH=src python -m unittest discover -s tests
```
