from __future__ import annotations

import json
from pathlib import Path

import pytest

from code_rag.cli import main


def test_index_and_search_from_the_command_line(sample_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    common = ["--repo", str(sample_repo), "--embedder", "hashing", "--chunker", "python"]
    assert main(["index", *common]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["files_added"] == 8

    assert main(["search", *common, "exponential backoff retry fetch", "-k", "2"]) == 0
    first_line = capsys.readouterr().out.splitlines()[0]
    assert "web/src/api.js" in first_line and "fetchJson" in first_line


def test_chunk_command_prints_json_lines(sample_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = sample_repo / "inventory" / "pricing.py"
    assert main(["chunk", str(target), "--chunker", "python"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["language"] == "python"
    assert [c["symbol"] for c in result["chunks"] if c["kind"] == "function"] == [
        "volume_discount", "price_with_tax", "apply_coupon",
    ]
