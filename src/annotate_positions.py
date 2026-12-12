"""Interactively review solver positions and save annotations to CSV.

The worksheet schema is documented in ``data/annotation/ANNOTATION_GUIDE.md``.
Board coordinates, piece symbols, and FEN parsing use python-chess:
https://python-chess.readthedocs.io/en/latest/core.html.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chess

try:
    from .puzzle_positions import TACTIC_THEMES
except ImportError:
    from puzzle_positions import TACTIC_THEMES

VALID_STATUSES = {"pending", "weak_auto_labeled", "reviewed", "no_supported_tactic", "uncertain"}


def _hash_file(path: Path) -> str:
    """Compute SHA-256 for the updated worksheet."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_csv_write(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    """Replace the annotation sheet atomically so each answer is durable."""
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="", delete=False,
                                    dir=path.parent, prefix=f"{path.stem}_", suffix=".tmp") as handle:
        temporary = Path(handle.name)
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    try:
        os.replace(temporary, path)
    except PermissionError as exc:
        raise PermissionError(
            f"Cannot update {path}; close it in Excel or another editor, then rerun the CLI."
        ) from exc
    finally:
        if temporary.exists():
            temporary.unlink()


def _atomic_json_write(path: Path, data: dict[str, Any]) -> None:
    """Atomically update progress and worksheet checksum in the manifest."""
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", delete=False,
                                    dir=path.parent, prefix=f"{path.stem}_", suffix=".tmp") as handle:
        temporary = Path(handle.name)
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
    try:
        os.replace(temporary, path)
    except PermissionError as exc:
        raise PermissionError(
            f"Cannot update {path}; close it in an editor, then rerun the CLI."
        ) from exc
    finally:
        if temporary.exists():
            temporary.unlink()


def _read_sheet(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read the spreadsheet-compatible CSV while preserving its columns."""
    if not path.is_file():
        raise FileNotFoundError(f"Annotation sheet not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"Annotation sheet has no header row: {path}")
        required = {"puzzle_id", "fen_before_solver_move", "solution_move_san",
                    "puzzle_tactic_tags_context_only", "review_status", "reviewed_tactics",
                    "reviewer_notes", "correct_next_move_san", "correct_next_move_uci"}
        missing = sorted(required - set(reader.fieldnames))
        if missing:
            raise ValueError(f"Annotation sheet is missing required columns: {missing}")
        rows = list(reader)
    for row_number, row in enumerate(rows, start=2):
        status = row.get("review_status", "pending") or "pending"
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid review_status on CSV row {row_number}: {status!r}")
        labels = [label.strip() for label in (row.get("reviewed_tactics") or "").split(";")
                  if label.strip()]
        unknown = sorted(set(labels) - TACTIC_THEMES)
        if unknown:
            raise ValueError(f"Unknown reviewed_tactics on CSV row {row_number}: {unknown}")
        if status == "reviewed" and not labels:
            raise ValueError(f"CSV row {row_number} is marked reviewed but has no tactic labels")
        if status == "weak_auto_labeled" and not labels:
            raise ValueError(f"CSV row {row_number} is marked weak_auto_labeled but has no tactic labels")
        if status == "no_supported_tactic" and labels:
            raise ValueError(f"CSV row {row_number} has tactic labels but is marked no_supported_tactic")
    return list(reader.fieldnames), rows


def _board_unicode(fen: str) -> str:
    """Render a board using Unicode chess-piece glyphs for terminal display."""
    board = chess.Board(fen)
    lines = ["    a   b   c   d   e   f   g   h", "  +---+---+---+---+---+---+---+---+"]
    glyphs = {
        "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
        "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
    }
    for rank in range(7, -1, -1):
        cells = []
        for file_index in range(8):
            piece = board.piece_at(chess.square(file_index, rank))
            cells.append(glyphs[piece.symbol()] if piece else " ")
        lines.append(f"{rank + 1} | " + " | ".join(cells) + f" | {rank + 1}")
        lines.append("  +---+---+---+---+---+---+---+---+")
    lines.append("    a   b   c   d   e   f   g   h")
    return "\n".join(lines)


def _display_position(row: dict[str, str], index: int, total: int,
                      show_puzzle_tags: bool = True) -> None:
    """Print puzzle metadata, source-tag context, and board diagram."""
    print("\n" + "=" * 72)
    print(f"Position {index + 1} of {total} | Puzzle {row['puzzle_id']} | "
          f"Rating {row.get('puzzle_rating', '')} ({row.get('puzzle_rating_band', '')})")
    print(f"Puzzle line length: {row.get('puzzle_move_count', '')} moves/plies "
          "(includes the opponent's setup move and subsequent puzzle line)")
    print(f"Correct next move (puzzle solution): {row.get('correct_next_move_san', '')} "
          f"[{row.get('correct_next_move_uci', '')}] | "
          f"Side to move: {row.get('side_to_move', '')}")
    if show_puzzle_tags:
        print("Whole-puzzle tactic tags (context only): "
              + (row.get("puzzle_tactic_tags_context_only", "") or "(none)"))
        print("These puzzle themes are not position labels; annotate this board independently.")
    else:
        print("Whole-puzzle tactic tags are hidden; enter t to reveal them for this puzzle.")
    print(_board_unicode(row["fen_before_solver_move"]))
    print("FEN: " + row["fen_before_solver_move"])


def _annotation_input() -> tuple[str, ...] | None:
    """Prompt for one or more tactics, no-tactic, uncertainty, skip, or quit."""
    labels_by_lower = {theme.lower(): theme for theme in TACTIC_THEMES}
    while True:
        try:
            answer = input("Tactics (semicolon-separated), n=no supported tactic, "
                           "u=uncertain, t=show puzzle tags, ?=show labels, "
                           "s=skip, q=save and quit: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nStopping; prior answers have already been saved.")
            return None
        command = answer.lower()
        if command in {"q", "quit"}:
            return None
        if command in {"s", "skip"}:
            return "skip", ""
        if command in {"?", "help"}:
            print("Allowed tactic labels:")
            print("; ".join(sorted(TACTIC_THEMES)))
            continue
        if command in {"t", "tags", "puzzle_tags"}:
            return ("show_puzzle_tags",)
        if command in {"n", "none", "no", "no_supported_tactic"}:
            return "no_supported_tactic", ""
        if command in {"u", "uncertain"}:
            try:
                note = input("Optional note about uncertainty: ").strip()
            except (EOFError, KeyboardInterrupt):
                note = ""
            return "uncertain", note
        raw_labels = [part.strip() for part in answer.replace(",", ";").split(";") if part.strip()]
        if not raw_labels:
            print("Enter at least one tactic label, or choose n/u/s/q.")
            continue
        unknown = sorted({label for label in raw_labels if label.lower() not in labels_by_lower})
        if unknown:
            print("Unrecognized label(s): " + ", ".join(unknown) + ". Type ? to list valid labels.")
            continue
        normalized = sorted({labels_by_lower[label.lower()] for label in raw_labels})
        try:
            note = input("Optional reviewer note (Enter to skip): ").strip()
        except (EOFError, KeyboardInterrupt):
            note = ""
        return "reviewed", ";".join(normalized), note


def _update_manifest(csv_path: Path, rows: list[dict[str, str]]) -> None:
    """Refresh worksheet checksum and review counts after each saved response."""
    manifest_path = csv_path.parent / "annotation_manifest.json"
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    status_counts = Counter(row.get("review_status", "pending") or "pending" for row in rows)
    artifact = manifest.setdefault("artifacts", {}).setdefault(csv_path.name, {})
    artifact.update({"path": str(csv_path), "sha256": _hash_file(csv_path),
                     "bytes": csv_path.stat().st_size})
    manifest["annotation_progress"] = {
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_positions": len(rows),
        "review_status_counts": dict(sorted(status_counts.items())),
        "completed_positions": len(rows) - status_counts["pending"],
    }
    _atomic_json_write(manifest_path, manifest)


def annotate_positions(csv_path: Path, include_reviewed: bool = False,
                       include_auto_labeled: bool = False,
                       limit: int | None = None,
                       show_puzzle_tags: bool = True) -> dict[str, int]:
    """Interactively annotate pending positions and save after each answer."""
    fieldnames, rows = _read_sheet(csv_path)
    if not include_reviewed:
        selected_indices = [index for index, row in enumerate(rows)
                            if (row.get("review_status") or "pending") == "pending"
                            or (include_auto_labeled and row.get("review_status") == "weak_auto_labeled")]
    else:
        selected_indices = list(range(len(rows)))
    if limit is not None:
        selected_indices = selected_indices[:max(0, limit)]
    totals = Counter(row.get("review_status", "pending") or "pending" for row in rows)
    print(f"Annotation sheet: {csv_path}")
    print(f"Positions to review this session: {len(selected_indices)} of {len(rows)}")
    print(f"Current status counts: {dict(sorted(totals.items()))}")

    completed_this_session = 0
    for display_index, row_index in enumerate(selected_indices):
        row = rows[row_index]
        try:
            chess.Board(row["fen_before_solver_move"])
        except ValueError as exc:
            print(f"Skipping invalid FEN for puzzle {row.get('puzzle_id')}: {exc}")
            continue
        _display_position(row, display_index, len(selected_indices), show_puzzle_tags)
        while True:
            response = _annotation_input()
            if response is not None and response[0] == "show_puzzle_tags":
                print("Whole-puzzle tactic tags (context only): "
                      + (row.get("puzzle_tactic_tags_context_only", "") or "(none)"))
                print("These puzzle themes are not position labels; annotate this board independently.")
                continue
            break
        if response is None:
            break
        if response[0] == "skip":
            continue
        status, *values = response
        if status == "reviewed":
            labels, note = values
            row["reviewed_tactics"] = labels
            row["reviewer_notes"] = note
        elif status == "uncertain":
            row["reviewed_tactics"] = ""
            row["reviewer_notes"] = values[0]
        else:
            row["reviewed_tactics"] = ""
            row["reviewer_notes"] = ""
        row["review_status"] = status
        _atomic_csv_write(csv_path, fieldnames, rows)
        _update_manifest(csv_path, rows)
        completed_this_session += 1
        print(f"Saved: {status}" + (f" — {row['reviewed_tactics']}" if row["reviewed_tactics"] else ""))

    current = Counter(row.get("review_status", "pending") or "pending" for row in rows)
    print(f"\nSaved {completed_this_session} annotation(s) this session.")
    print("Current status counts: " + json.dumps(dict(sorted(current.items()))))
    return {"saved_this_session": completed_this_session, **dict(current)}


def main() -> None:
    """Parse CLI options and start the interactive annotation session."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path,
                        default=Path("data/annotation/solver_position_annotations.csv"),
                        help="Editable annotation worksheet CSV")
    parser.add_argument("--include-reviewed", action="store_true",
                        help="Review all rows, including previously completed rows")
    parser.add_argument("--include-auto-labeled", action="store_true",
                        help="Review pending rows and weak single-theme auto-labels")
    parser.add_argument("--show-puzzle-tags", action="store_true",
                        default=True,
                        help="Display whole-puzzle tactic tags (the default)")
    parser.add_argument("--limit", type=int,
                        help="Review at most this many pending positions during this session")
    parser.add_argument("--list-labels", action="store_true",
                        help="Print all valid tactic labels and exit")
    args = parser.parse_args()
    if args.list_labels:
        print("\n".join(sorted(TACTIC_THEMES)))
        return
    annotate_positions(args.csv, args.include_reviewed, args.include_auto_labeled,
                       args.limit, args.show_puzzle_tags)


if __name__ == "__main__":
    main()
