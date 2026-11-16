"""SM-2 spaced repetition, applied per topic."""

import math
from dataclasses import dataclass

MASTERY_THRESHOLD = 0.8
MIN_EASINESS = 1.3


@dataclass(frozen=True)
class ReviewState:
    easiness: float = 2.5
    repetitions: int = 0
    interval_days: int = 0


def quality_from_score(score: float) -> int:
    # Half up: round() goes to the even neighbour, which would make 0.5 a lapse while 0.51 passes.
    # Rounding first drops float noise: the mean of 1, 2/3, 1/3, 0 is 0.49999999999999994, not 0.5.
    return math.floor(round(min(max(score, 0.0), 1.0) * 5, 9) + 0.5)


def next_review(state: ReviewState, score: float) -> ReviewState:
    quality = quality_from_score(score)
    lapse = 5 - quality
    easiness = max(MIN_EASINESS, state.easiness + 0.1 - lapse * (0.08 + lapse * 0.02))
    if quality < 3:
        return ReviewState(easiness=easiness, repetitions=0, interval_days=1)
    repetitions = state.repetitions + 1
    if repetitions == 1:
        interval = 1
    elif repetitions == 2:
        interval = 6
    else:
        interval = round(state.interval_days * easiness)
    return ReviewState(easiness=easiness, repetitions=repetitions, interval_days=interval)
