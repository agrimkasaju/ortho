"""Unit tests for profile loader and storytelling validators."""

from ortho.brain.profile_loader import ProfileLoader
from ortho.brain.validators import StorytellingValidator


def test_profile_loader():
    loader = ProfileLoader()
    profile = loader.get_raw_profile()
    assert "Agrim Kasaju" in profile
    assert "Carleton University" in profile
    assert "Lumentum" in profile
    assert "Anubis" in profile


def test_validator_char_limit():
    short_text = "Built CPU scheduling simulator in C++ on Linux with POSIX threads."
    ok, count = StorytellingValidator.validate_char_limit(short_text, max_chars=200)
    assert ok is True
    assert count == len(short_text)

    long_text = "A" * 205
    ok, count = StorytellingValidator.validate_char_limit(long_text, max_chars=200)
    assert ok is False
    assert count == 205


def test_validator_parenthetical_syntax():
    bad_text = "Allocated shared memory (malloc()) and initialized locks (pthread_mutex_init())."
    ok, matches = StorytellingValidator.validate_no_parenthetical_syntax(bad_text)
    assert ok is False
    assert len(matches) == 2
    assert "(malloc())" in matches
    assert "(pthread_mutex_init())" in matches

    good_text = "Allocated shared memory buffers and synchronized concurrent processes using POSIX semaphores."
    ok, matches = StorytellingValidator.validate_no_parenthetical_syntax(good_text)
    assert ok is True
    assert len(matches) == 0


def test_validator_hyperbole():
    bad_text = "I seamlessly revolutionized edge AI pipelines with cutting-edge models."
    ok, found = StorytellingValidator.validate_no_hyperbole(bad_text)
    assert ok is False
    assert "seamlessly" in found
    assert "cutting-edge" in found

    good_text = "Quantized TensorFlow Lite models to INT8 precision, reducing memory footprint by 75% on Raspberry Pi."
    ok, found = StorytellingValidator.validate_no_hyperbole(good_text)
    assert ok is True
    assert len(found) == 0


def test_validator_compression():
    over_budget_text = (
        "Additionally, I implemented a CPU scheduling simulator in C++ utilizing POSIX threads and semaphores "
        "in order to prevent race conditions across concurrent producer-consumer processes under high thread contention."
    )
    assert len(over_budget_text) > 200

    compressed = StorytellingValidator.compress_text(over_budget_text, max_chars=200)
    assert len(compressed) <= 200
    assert "CPU scheduling simulator" in compressed
    assert "POSIX threads" in compressed


def test_validator_outreach_bounds_openers_and_metrics():
    ok_bounds, n_short = StorytellingValidator.validate_char_bounds("Hi Priya, short note.", min_chars=200, max_chars=300)
    assert ok_bounds is False
    assert n_short < 200

    good_note = (
        "Hi Priya, I'm an ambitious systems student who builds projects end to end instead of waiting around. "
        "I trained my own wake-word model for an edge voice assistant I shipped, and I'd love to hear how your AGI team works."
    )
    assert 200 <= len(good_note) <= 300
    assert StorytellingValidator.validate_outreach_draft(good_note, is_followup=False, min_chars=200, max_chars=300) == []

    bad_note = (
        "Hi Priya, I am a Computer Systems Engineering student at Carleton University and work at Lumentum "
        "where I automated 50+ suites and cut runtime by 35% using cutting-edge synergy on 10 devices."
    )
    violations = StorytellingValidator.validate_outreach_draft(bad_note, is_followup=False, min_chars=200, max_chars=300)
    assert any("too short" in v.lower() for v in violations)
    assert any("generic" in v.lower() for v in violations)
    assert any("buzzwords" in v.lower() for v in violations)
    assert any("at most 1 metric" in v.lower() for v in violations)
