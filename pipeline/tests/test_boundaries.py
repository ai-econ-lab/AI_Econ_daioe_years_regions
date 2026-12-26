"""Tests for the county codes of the boundary file."""

import pytest

from geo.boundaries import ISO_TO_SCB, check_county_codes

SCB_CODES = sorted(ISO_TO_SCB.values())


def test_mapping_covers_21_distinct_counties() -> None:
    """Every ISO code maps to its own SCB code."""
    assert len(ISO_TO_SCB) == 21
    assert len(set(ISO_TO_SCB.values())) == 21


def test_complete_mapping_passes() -> None:
    """The full set of codes is accepted."""
    check_county_codes(SCB_CODES, SCB_CODES)


def test_unmapped_county_fails() -> None:
    """A county without an SCB code is rejected."""
    with pytest.raises(ValueError, match="Expected 21 mapped"):
        check_county_codes([*SCB_CODES[:-1], None], SCB_CODES)


def test_wrong_count_fails() -> None:
    """A missing county is rejected."""
    with pytest.raises(ValueError, match="Expected 21 mapped"):
        check_county_codes(SCB_CODES[:-1], SCB_CODES)


def test_codes_must_match_the_dataset() -> None:
    """Boundaries for other counties than the dataset has are rejected."""
    other = [*SCB_CODES[:-1], "99"]
    with pytest.raises(ValueError, match="do not match"):
        check_county_codes(SCB_CODES, other)
