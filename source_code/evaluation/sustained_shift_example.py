"""Recover the published synthetic shift example from its original unit-test fixture."""
import ast
import json
from fractions import Fraction
from itertools import accumulate, combinations


def read_example(root):
    relative_source = 'code/verify_review.py'
    tree = ast.parse((root / relative_source).read_text(encoding='utf-8'))
    function, = [f for f in tree.body if isinstance(f, ast.FunctionDef)
                 and f.name == 'check_shift_assumption']
    fixtures, = [loop.iter for loop in function.body if isinstance(loop, ast.For)
                 and isinstance(loop.target, ast.Tuple)]
    label = 'older_weight_larger'
    weights = dict(ast.literal_eval(fixtures))[label]
    assignment, = [node for node in ast.walk(function) if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == 'level'
                           for target in node.targets)]
    fraction = assignment.value
    if not (isinstance(fraction, ast.Call) and isinstance(fraction.func, ast.Name)
            and fraction.func.id == 'Fraction' and len(fraction.args) == 2):
        raise ValueError('The source fixture no longer specifies a fixed rational level.')
    level = Fraction(*(ast.literal_eval(arg) for arg in fraction.args))
    threshold = (1 - level) * sum(weights)
    count = next(size for size in range(1, len(weights) + 1)
                 if any(sum(group) >= threshold for group in combinations(weights, size)))
    time = next(r for r, mass in enumerate(accumulate(weights), 1) if mass >= threshold)
    saved_file = 'qa/review-checks.json'
    saved = json.loads((root / saved_file).read_text(encoding='utf-8'))['shift_assumption_synthetic'][label]
    if (count, time) != (saved['replacement_count'], saved['admissions_until_first_selection']):
        raise ValueError('The exact mass calculation differs from the archived synthetic selection test.')
    return {'label': label, 'weights': weights, 'level': level, 'count': count, 'time': time,
            'weights_source': f'{relative_source}:{fixtures.lineno}',
            'level_source': f'{relative_source}:{assignment.lineno}',
            'outcome_source': relative_source + ' + ' + saved_file}
