from __future__ import annotations

import unittest
from typing import cast

from app.models.question import QuestionDocument
from app.services.adaptive_engine import AdaptiveEngine


class AdaptiveEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = AdaptiveEngine(
            min_ability=0.1, max_ability=1.0, learning_rate=0.15
        )

    def test_hard_correct_moves_ability_more_than_easy_correct(self) -> None:
        base_ability = 0.5
        easy_after = self.engine.update_ability(
            base_ability, difficulty=0.2, is_correct=True
        )
        hard_after = self.engine.update_ability(
            base_ability, difficulty=0.8, is_correct=True
        )

        self.assertGreater(hard_after - base_ability, easy_after - base_ability)

    def test_easy_miss_drops_ability_more_than_hard_miss(self) -> None:
        base_ability = 0.5
        easy_after = self.engine.update_ability(
            base_ability, difficulty=0.2, is_correct=False
        )
        hard_after = self.engine.update_ability(
            base_ability, difficulty=0.8, is_correct=False
        )

        self.assertGreater(base_ability - easy_after, base_ability - hard_after)

    def test_ability_is_clamped_to_bounds(self) -> None:
        self.assertEqual(
            self.engine.update_ability(0.98, difficulty=0.95, is_correct=True), 1.0
        )
        self.assertEqual(
            self.engine.update_ability(0.11, difficulty=0.1, is_correct=False), 0.1
        )

    def test_repeated_correct_answers_move_ability_upward(self) -> None:
        ability = 0.5

        for _ in range(4):
            ability = self.engine.update_ability(
                ability,
                difficulty=0.6,
                is_correct=True,
            )

        self.assertGreater(ability, 0.5)

    def test_repeated_incorrect_answers_move_ability_downward(self) -> None:
        ability = 0.5

        for _ in range(4):
            ability = self.engine.update_ability(
                ability,
                difficulty=0.4,
                is_correct=False,
            )

        self.assertLess(ability, 0.5)

    def test_tie_break_prefers_less_seen_topic(self) -> None:
        questions = [
            QuestionDocument(
                id="q1",
                prompt="Question one",
                options=["A. one", "B. two", "C. three", "D. four"],
                correct_answer="A",
                difficulty=0.4,
                topic="Algebra",
                tags=["linear equations"],
            ),
            QuestionDocument(
                id="q2",
                prompt="Question two",
                options=["A. one", "B. two", "C. three", "D. four"],
                correct_answer="A",
                difficulty=0.6,
                topic="Geometry",
                tags=["triangles"],
            ),
        ]

        selected = self.engine.select_next_question(
            questions=questions,
            current_ability=0.5,
            previous_topics=["Algebra", "Algebra"],
        )

        self.assertIsNotNone(selected)
        selected_question = cast(QuestionDocument, selected)
        self.assertEqual(selected_question.topic, "Geometry")


if __name__ == "__main__":
    unittest.main()
