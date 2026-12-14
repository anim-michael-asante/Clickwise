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
    expected_codes = frozenset(flag.code for flag in expected)
    selected = frozenset(selected_elements)
    selected_elements_only = frozenset(
        value.removeprefix('area:')
        for value in selected
        if value in expected_by_element or value.removeprefix('area:') in expected_by_element
    )
    explicit_codes = frozenset(
        value.removeprefix('cue:')
        for value in selected
        if value.startswith('cue:')
    )
    # Keep the old element-only submission format working for existing attempts
    # and callers. New form submissions select individual cues explicitly.
    uses_new_form = any(value.startswith(('cue:', 'area:')) for value in selected)
    uses_new_form = uses_new_form or any(value.startswith('decoy:') for value in selected)
    if uses_new_form:
        found = explicit_codes & expected_codes
    else:
        found = frozenset(
            flag.code
            for element in selected_elements_only
            for flag in expected_by_element.get(element, ())
        )
    missed = expected_codes - found
    false_elements = (
        selected_elements_only - frozenset(expected_by_element)
    ) | frozenset(value for value in selected if value.startswith('decoy:'))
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
