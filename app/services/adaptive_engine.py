from __future__ import annotations

import math
from collections import Counter

from app.models.question import QuestionDocument


class AdaptiveEngine:
    def __init__(
        self, min_ability: float, max_ability: float, learning_rate: float
    ) -> None:
        self.min_ability = min_ability
        self.max_ability = max_ability
        self.learning_rate = learning_rate

    def expected_probability(self, current_ability: float, difficulty: float) -> float:
        return 1 / (1 + math.exp(-(current_ability - difficulty)))

    def update_ability(
        self, current_ability: float, difficulty: float, is_correct: bool
    ) -> float:
        expected_probability = self.expected_probability(current_ability, difficulty)

        if is_correct:
            updated_ability = current_ability + self.learning_rate * (
                1 - expected_probability
            )
        else:
            updated_ability = (
                current_ability - self.learning_rate * expected_probability
            )

        return round(self._clamp(updated_ability), 4)

    def select_next_question(
        self,
        questions: list[QuestionDocument],
        current_ability: float,
        previous_topics: list[str],
    ) -> QuestionDocument | None:
        if not questions:
            return None

        topic_counts = Counter(previous_topics)
        return min(
            questions,
            key=lambda question: (
                abs(question.difficulty - current_ability),
                topic_counts[question.topic],
                question.difficulty,
                question.prompt,
            ),
        )

    def _clamp(self, value: float) -> float:
        return max(self.min_ability, min(self.max_ability, value))
