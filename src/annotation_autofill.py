"""Shared weak-label propagation rules for annotation artifacts."""
from __future__ import annotations

from collections.abc import Iterable


def labels_for_position(
    puzzle_tags: Iterable[str], position_count: int, position_number: int
) -> tuple[tuple[str, ...], str | None]:
    """Return weak labels and the rule name for one solver position.

    Args:
        puzzle_tags: Target tactic tags associated with the puzzle.
        position_count: Number of solver-decision positions in the puzzle.
        position_number: One-based position ordinal in the solver sequence.

    Returns:
        A sorted tuple of labels and the applied policy name, or an empty tuple
        and ``None`` when no propagation policy applies.
    """
    tags = tuple(sorted(set(puzzle_tags)))
    if not tags or position_count < 1 or not 1 <= position_number <= position_count:
        return (), None

    mate_tags = tuple(tag for tag in tags if tag.endswith("Mate"))
    if position_count == 1:
        return tags, "single_position_all_tags"
    if mate_tags and len(mate_tags) == len(tags):
        return tags, "mate_only_all_positions"
    if len(tags) == 1:
        return tags, "single_tag_all_positions"

    if (
        position_count == 2
        and len(tags) == 3
        and set(tags) == {"attraction", "sacrifice", *mate_tags}
        and len(mate_tags) == 1
    ):
        return (tags if position_number == 1 else mate_tags), "attraction_sacrifice_mate_two_positions"

    if position_count == 2 and "sacrifice" in tags and mate_tags:
        labels = mate_tags + (("sacrifice",) if position_number == 1 else ())
        return tuple(sorted(labels)), "sacrifice_mate_two_positions"

    return (), None
