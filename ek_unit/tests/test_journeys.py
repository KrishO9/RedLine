"""A quick sample of random whole journeys. For thousands: .venv/bin/python tests/journeys.py 3000"""
import pytest, journeys
@pytest.mark.parametrize("block", range(8))
def test_random_journeys(block):
    bad = [(s, p) for s, _, p in map(journeys.journey, range(block * 10, block * 10 + 10)) if p]; assert not bad
