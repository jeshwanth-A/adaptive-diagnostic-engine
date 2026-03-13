from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.models.question import QuestionDocument


PROJECT_ROOT = Path(__file__).resolve().parents[1]
QUESTION_FILE = PROJECT_ROOT / "data" / "questions.json"


class QuestionBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        raw_questions = json.loads(QUESTION_FILE.read_text(encoding="utf-8"))
        cls.questions = [
            QuestionDocument.model_validate(item) for item in raw_questions
        ]

    def test_question_bank_has_believable_size(self) -> None:
        self.assertGreaterEqual(len(self.questions), 30)

    def test_prompts_are_unique(self) -> None:
        prompts = [question.prompt for question in self.questions]
        self.assertEqual(len(prompts), len(set(prompts)))

    def test_question_bank_spans_difficulty_bands(self) -> None:
        easy = [question for question in self.questions if question.difficulty < 0.35]
        medium = [
            question for question in self.questions if 0.35 <= question.difficulty < 0.7
        ]
        hard = [question for question in self.questions if question.difficulty >= 0.7]

        self.assertGreaterEqual(len(easy), 8)
        self.assertGreaterEqual(len(medium), 8)
        self.assertGreaterEqual(len(hard), 8)

    def test_question_bank_covers_multiple_topics(self) -> None:
        topics = {question.topic for question in self.questions}
        self.assertGreaterEqual(len(topics), 10)

    def test_answer_keys_match_reviewed_expectations(self) -> None:
        expected_answers = {
            "The average of five consecutive odd integers is 19. What is the greatest of the five integers?": "C",
            'The word "mitigate" most nearly means:': "C",
            "A bookstore sells a GRE prep guide for 4 dollars less than three times the price of a vocabulary workbook. If the guide costs 17 dollars, what is the price of the workbook?": "C",
            "Although the essay is polemical, it is meticulously sourced; its tone is heated, but its evidence is substantial. The author of the essay would most likely defend it as:": "B",
            "In a coordinate plane, a rectangle has length 10 units and perimeter 34 units. What is the rectangle's width?": "B",
            "If n is divisible by 6, which of the following must be true?": "B",
            "A town's population increased from 80,000 to 92,000. By what percent did the population increase?": "B",
            "Rather than ___ the disagreement, the mediator tried to identify the narrow point on which both sides already agreed.": "A",
            "If x + y = 14 and x - y = 4, what is the value of x?": "C",
            "A circle has radius 6. What is its area?": "C",
            "If two fair coins are flipped, what is the probability of getting exactly one head?": "C",
            "Critics call the policy expensive, but supporters argue that reducing teacher turnover will save districts money over time. The supporters justify the policy mainly by pointing to:": "B",
            "A printer produces 18 pages in 3 minutes at a constant rate. At that rate, how many pages will it produce in 7 minutes?": "B",
            "If 3x - 5 > 10, which of the following is true?": "C",
            'The word "equivocal" most nearly means:': "A",
            "What is the median of the set {3, 5, 8, 11, 13, 18}?": "B",
            "What is the remainder when 7^2 is divided by 5?": "D",
            "A right triangle has legs of length 8 and 15. What is the length of the hypotenuse?": "C",
            "Because the report drew conclusions from only two interviews, the committee found its methodology ___.": "B",
            "If 2^x * 4^(x - 1) = 32, what is the value of x?": "B",
            "Recent studies suggest that city trees lower summer cooling costs, but only when canopies are dense enough to shade roofs directly. Which inference is best supported by the statement above?": "B",
            "If 2(x - 3) > x + 5, which of the following is true?": "D",
            'The word "pellucid" most nearly means:': "B",
            "How many distinct three-letter arrangements can be made from the letters A, B, C, and D if no letter is repeated?": "C",
            "A square and a circle have the same perimeter. If the square has side length 4, what is the area of the circle?": "C",
            "What is the units digit of 7^43?": "B",
            "A historian argues that a decline in buried coin hoards proves long-distance trade collapsed. Which of the following, if true, most seriously weakens the argument?": "B",
            "A bag contains 4 black marbles, 3 white marbles, and 2 gold marbles. If two marbles are drawn without replacement, what is the probability that both are gold?": "C",
            "If x is 20 percent greater than y and y is 25 percent less than z, then x is what percent of z?": "B",
            "The biographer is notably ___: although admiring her subject, she never overlooks his mistakes or exaggerates his virtues.": "B",
        }

        actual_answers = {
            question.prompt: question.correct_answer for question in self.questions
        }
        self.assertEqual(actual_answers, expected_answers)


if __name__ == "__main__":
    unittest.main()
