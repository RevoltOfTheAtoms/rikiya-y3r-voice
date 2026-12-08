"""Tab-separated text files: the format every intermediate table of the pipeline uses."""

from pathlib import Path


def read_tsv(path: str | Path) -> list[list[str]]:
    """Non-empty rows, split on tabs."""
    with open(path, encoding="utf8") as f:
        return [line.rstrip("\n").split("\t") for line in f if line.strip()]
