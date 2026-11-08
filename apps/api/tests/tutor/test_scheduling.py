import pytest

from study_tutor.tutor.scheduling import ReviewState, next_review, quality_from_score


@pytest.mark.parametrize(
    ("score", "quality"), [(0.0, 0), (0.33, 2), (0.67, 3), (1.0, 5), (-1.0, 0), (2.0, 5)]
)
def test_quality_from_score(score: float, quality: int) -> None:
    assert quality_from_score(score) == quality


@pytest.mark.parametrize(("score", "quality"), [(0.5, 3), (0.3, 2), (0.7, 4), (0.1, 1), (0.9, 5)])
def test_quality_rounds_halves_up(score: float, quality: int) -> None:
    assert quality_from_score(score) == quality


def test_half_marks_pass_like_anything_above_them() -> None:
    assert next_review(ReviewState(), 0.5).repetitions == 1
    assert next_review(ReviewState(), 0.51).repetitions == 1


def test_perfect_scores_grow_the_interval() -> None:
    first = next_review(ReviewState(), 1.0)
    second = next_review(first, 1.0)
    third = next_review(second, 1.0)

    assert (first.repetitions, first.interval_days) == (1, 1)
    assert (second.repetitions, second.interval_days) == (2, 6)
    assert third.repetitions == 3
    assert third.interval_days == 17  # round(6 * 2.8)
    assert third.easiness == pytest.approx(2.8)


def test_failure_resets_repetitions_and_lowers_easiness() -> None:
    state = next_review(ReviewState(easiness=2.5, repetitions=3, interval_days=17), 0.0)

    assert (state.repetitions, state.interval_days) == (0, 1)
    assert state.easiness == pytest.approx(1.7)


def test_easiness_never_drops_below_minimum() -> None:
    state = ReviewState(easiness=1.3)
    assert next_review(state, 0.0).easiness == pytest.approx(1.3)


def test_borderline_pass_counts_as_a_repetition() -> None:
    state = next_review(ReviewState(), 0.67)
    assert (state.repetitions, state.interval_days) == (1, 1)
    assert state.easiness == pytest.approx(2.36)


def test_quality_ignores_float_noise_around_a_half() -> None:
    mean = sum([1, 2 / 3, 1 / 3, 0]) / 4  # 0.49999999999999994, a half in everything but representation

    assert mean < 0.5
    assert quality_from_score(mean) == 3
    assert next_review(ReviewState(), mean).repetitions == 1
