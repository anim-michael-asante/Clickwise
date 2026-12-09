from dataclasses import dataclass


HINT_COST = 2
RED_FLAG_BONUS = 2
FALSE_FLAG_PENALTY = 1


@dataclass(frozen=True)
class LabScore:
    total: int
    verdict_correct: bool
    found_codes: frozenset[str]
    missed_codes: frozenset[str]
    false_elements: frozenset[str]


def score_lab_attempt(lab, verdict, selected_elements, hints_used):
    expected = list(lab.red_flags.all())
    expected_by_element = {}
    for flag in expected:
        expected_by_element.setdefault(flag.element, []).append(flag)
    selected = frozenset(selected_elements)
    found = frozenset(
        flag.code
        for element in selected
        for flag in expected_by_element.get(element, ())
    )
    expected_codes = frozenset(flag.code for flag in expected)
    missed = expected_codes - found
    false_elements = selected - frozenset(expected_by_element)
    verdict_correct = verdict == lab.correct_verdict
    base = lab.points_value if verdict_correct else 0
    score = max(
        0,
        base + len(found) * RED_FLAG_BONUS
        - len(false_elements) * FALSE_FLAG_PENALTY
        - hints_used * HINT_COST,
    )
    return LabScore(
        total=score,
        verdict_correct=verdict_correct,
        found_codes=found,
        missed_codes=missed,
        false_elements=false_elements,
    )
