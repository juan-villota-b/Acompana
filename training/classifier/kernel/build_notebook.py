"""Build the Kaggle notebook from the canonical train_classifier.py source."""
from __future__ import annotations

import re
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "train_classifier.py"
TARGET = HERE / "acompana-clasificador-billetes.ipynb"


def parse_cells(text: str):
    cells = []
    current_kind = None
    current_lines: list[str] = []

    def flush():
        nonlocal current_kind, current_lines
        if current_kind is None:
            return
        if current_kind == "markdown":
            content = "\n".join(line[2:] if line.startswith("# ") else line[1:] for line in current_lines).strip()
            if content:
                cells.append(nbf.v4.new_markdown_cell(content))
        else:
            content = "\n".join(current_lines).strip("\n")
            if content.strip():
                cells.append(nbf.v4.new_code_cell(content))
        current_kind = None
        current_lines = []

    for line in text.splitlines():
        if line.startswith("# %%"):
            flush()
            current_kind = "markdown" if "[markdown]" in line else "code"
            continue
        if current_kind is not None:
            current_lines.append(line)
    flush()
    return cells


def main() -> None:
    notebook = nbf.v4.new_notebook()
    notebook["cells"] = parse_cells(SOURCE.read_text(encoding="utf-8"))
    notebook["metadata"] = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.11"},
    }
    nbf.write(notebook, TARGET)
    print(f"wrote {TARGET} with {len(notebook['cells'])} cells")


if __name__ == "__main__":
    main()
