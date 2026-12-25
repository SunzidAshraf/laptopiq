"""Meaning search: turn texts into vectors once, store them, and compare them with a request.

Run once after building the dataset: python -m laptopiq.search.vectors
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sqlite3
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
_VERSION = "1"  # raise it when the text below changes


class Embedder(Protocol):
    def passages(self, texts: Sequence[str]) -> np.ndarray: ...
    def question(self, text: str) -> np.ndarray: ...


def _unit(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.maximum(norms, 1e-12)).astype(np.float32)


class FastEmbedder:
    """A small embedding model that runs on an ordinary processor."""

    def __init__(self, download: bool = False) -> None:
        from fastembed import TextEmbedding

        default = Path.home() / ".cache" / "laptopiq"
        folder = Path(os.environ.get("LAPTOPIQ_MODEL_DIR", default))
        self._model = TextEmbedding(MODEL_NAME, cache_dir=str(folder),
                                    local_files_only=not download)

    def passages(self, texts: Sequence[str]) -> np.ndarray:
        return _unit(np.array(list(self._model.passage_embed(list(texts), batch_size=1))))

    def question(self, text: str) -> np.ndarray:
        return _unit(np.array(list(self._model.query_embed(text))))[0]


@dataclass(frozen=True)
class Vectors:
    ids: np.ndarray
    matrix: np.ndarray  # one row of length 1 per laptop

    def closeness(self, question: np.ndarray) -> np.ndarray:
        return self.matrix @ question


def texts(con: sqlite3.Connection, kind: str) -> tuple[list[int], list[str]]:
    """'reviews': what reviewers praised. 'specs': the generated description.

    Cons are not embedded, because 'loud fan' and 'quiet fan' have similar vectors.
    """
    if kind == "specs":
        rows = con.execute("SELECT id, description FROM laptops ORDER BY id").fetchall()
    else:
        rows = con.execute(
            "SELECT id, trim(coalesce(replace(pros, ' | ', '. '), '') || '. ' || "
            "coalesce(summary, '')) FROM reviews ORDER BY id").fetchall()
    return [r[0] for r in rows], [r[1] for r in rows]


def _fingerprint(ids: Sequence[int], values: Sequence[str]) -> str:
    joined = "\x00".join([MODEL_NAME, _VERSION, *(f"{i}\x01{t}" for i, t in
                                                 zip(ids, values, strict=True))])
    return hashlib.sha256(joined.encode()).hexdigest()


def _path(folder: Path, kind: str) -> Path:
    return folder / f"vectors_{kind}.npz"


def build(con: sqlite3.Connection, folder: Path, kind: str, embedder: Embedder) -> Vectors:
    ids, values = texts(con, kind)
    matrix = embedder.passages(values) if values else np.zeros((0, DIMENSIONS), np.float32)
    temporary = folder / f"vectors_{kind}.tmp.npz"
    np.savez(temporary, ids=np.array(ids, np.int64), matrix=matrix,
             fingerprint=np.array(_fingerprint(ids, values)))
    os.replace(temporary, _path(folder, kind))
    return Vectors(np.array(ids, np.int64), matrix)


def load(con: sqlite3.Connection, folder: Path, kind: str) -> Vectors | None:
    """None when the vectors are missing or were made from other data, so they are never mixed."""
    if not _path(folder, kind).exists():
        return None
    with np.load(_path(folder, kind), allow_pickle=False) as data:
        if str(data["fingerprint"]) != _fingerprint(*texts(con, kind)):
            return None
        return Vectors(data["ids"], data["matrix"])


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("../data/processed"))
    parser.add_argument("--kind", choices=("reviews", "specs"), nargs="+",
                        default=["reviews", "specs"])
    parser.add_argument("--download", action="store_true", help="download the 67 MB model")
    options = parser.parse_args()
    database = (options.data / "laptopiq.db").resolve()
    con = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
    embedder = None
    for kind in options.kind:
        if load(con, options.data, kind):
            print(f"{kind}: up to date")
            continue
        embedder = embedder or FastEmbedder(options.download)
        start = time.perf_counter()
        made = build(con, options.data, kind, embedder)
        print(f"{kind}: {len(made.ids)} vectors in {time.perf_counter() - start:.0f} s", flush=True)
    con.close()


if __name__ == "__main__":
    main()
