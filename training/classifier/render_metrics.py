#!/usr/bin/env python3
"""Render markdown tables from artifacts/metrics.json (no numbers are edited by hand)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "artifacts" / "metrics.json"
OUT = ROOT / "artifacts" / "metrics_tables.md"


def fmt(value, digits=4):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def confusion_table(matrix):
    names = ["100.000", "5.000", "50.000", "10.000", "2.000", "20.000", "1.000"]
    lines = ["| real \\ predicho | " + " | ".join(names) + " |", "|---|" + "---:|" * 7]
    for name, row in zip(names, matrix):
        lines.append(f"| **{name}** | " + " | ".join(str(int(x)) for x in row) + " |")
    return "\n".join(lines)


def main() -> None:
    data = json.loads(METRICS.read_text(encoding="utf-8"))
    sets = data["sets"]
    lines = ["## Resumen", "", "| Conjunto | n | Accuracy | Balanced accuracy | Top-3 |", "|---|---:|---:|---:|---:|"]
    order = ["val_real", "val_rot90", "val_rot270", "val_vertical", "test_real", "test_rot90", "test_rot270", "test_vertical"]
    for name in order:
        row = sets[name]
        lines.append(
            f"| {name} | {row['n']} | {fmt(row['accuracy'])} | {fmt(row['balanced_accuracy'])} | {fmt(row['top3_accuracy'])} |"
        )

    lines += ["", "## Recall por clase", ""]
    lines += ["| Denominación | test real | test vertical | val real |", "|---|---:|---:|---:|"]
    for denomination in ["100.000", "5.000", "50.000", "10.000", "2.000", "20.000", "1.000"]:
        lines.append(
            f"| {denomination} | {fmt(sets['test_real']['per_class'][denomination]['recall'])} | "
            f"{fmt(sets['test_vertical']['per_class'][denomination]['recall'])} | "
            f"{fmt(sets['val_real']['per_class'][denomination]['recall'])} |"
        )

    for name in ("val_real", "test_real", "test_vertical"):
        lines += ["", f"## Matriz de confusión — {name}", "", confusion_table(sets[name]["confusion_matrix"])]

    lines += ["", "## Confusión 5.000 ↔ 20.000", ""]
    for name in ("val_real", "val_vertical", "test_real", "test_vertical"):
        pair = sets[name]["pair_5000_20000"]
        lines.append(
            f"- **{name}**: 5.000→20.000 {pair['true_5000_pred_20000']}/{pair['true_5000_total']} "
            f"({fmt(pair['rate_5000_as_20000'])}); 20.000→5.000 {pair['true_20000_pred_5000']}/{pair['true_20000_total']} "
            f"({fmt(pair['rate_20000_as_5000'])})"
        )

    if "test_real_by_crop_size" in data:
        lines += ["", "## Test real por cuartil de tamaño de caja", ""]
        lines += ["| Cuartil | lado mín px | lado máx px | n | accuracy | 5.000→20.000 | 20.000→5.000 |", "|---:|---:|---:|---:|---:|---:|---:|"]
        for q in data["test_real_by_crop_size"]["quartiles"]:
            pair = q["pair_5000_20000"]
            lines.append(
                f"| {q['quartile']} | {fmt(q['crop_side_px_min'], 1)} | {fmt(q['crop_side_px_max'], 1)} | {q['n']} | "
                f"{fmt(q['accuracy'])} | {pair['true_5000_pred_20000']}/{pair['true_5000_total']} | "
                f"{pair['true_20000_pred_5000']}/{pair['true_20000_total']} |"
            )

    if "test_real_by_native_orientation" in data:
        lines += ["", "## Test real por orientación nativa", ""]
        for name, row in data["test_real_by_native_orientation"].items():
            pair = row["pair_5000_20000"]
            lines.append(
                f"- **{name}**: n={row['n']}, accuracy={fmt(row['accuracy'])}, balanced={fmt(row['balanced_accuracy'])}; "
                f"5.000→20.000 {pair['true_5000_pred_20000']}/{pair['true_5000_total']}, "
                f"20.000→5.000 {pair['true_20000_pred_5000']}/{pair['true_20000_total']}"
            )

    text = "\n".join(lines) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
