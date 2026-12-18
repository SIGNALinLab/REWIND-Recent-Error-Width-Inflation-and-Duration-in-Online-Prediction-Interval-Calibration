"""Run the archived synthetic suite with reference vector powers in its roundoff test."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from reference_power import geometric_weights


def main():
    source, output = (Path(arg).resolve() for arg in sys.argv[1:])
    sys.path.insert(0, str(source.parent))
    import fixtures
    import settings
    import synthetic_tests

    if not Path(synthetic_tests.__file__).samefile(source):
        raise ValueError("The reference worker imported a different synthetic suite.")
    draws = {}
    calls = Counter()

    class ReferenceDecay(np.ndarray):
        def __pow__(self, ages):
            r = np.asarray(self)
            cap = settings.CAP
            if (r.shape != (settings.N, 1) or not np.all(r == r[0, 0])
                    or not np.array_equal(ages, np.arange(cap))):
                raise ValueError("Unexpected decay or ages in the deterministic roundoff fixture.")
            value = float(r[0, 0])
            weights = np.asarray(geometric_weights(value, cap), dtype="<f8")
            key = value.hex()
            calls[key] += 1
            draws[key] = hashlib.sha256(weights.tobytes()).hexdigest()
            return np.broadcast_to(weights, (len(r), cap)).copy()

    original_uniform = fixtures.FixedGenerator.uniform

    def fixed_uniform(generator, low, high, size):
        value = original_uniform(generator, low, high, size)
        if (low, high) == (float(settings.RLO), float(settings.RHI)):
            return value.view(ReferenceDecay)
        return value

    original_case = synthetic_tests.Checks.test_R5_roundoff

    def reference_case(test):
        with patch.object(fixtures.FixedGenerator, "uniform", fixed_uniform):
            original_case(test)

    sys.argv = [str(source), "--out", str(output)]
    with patch.object(synthetic_tests.Checks, "test_R5_roundoff", reference_case):
        status = synthetic_tests.main()
    if status:
        return status
    fixtures_checked = synthetic_tests.DETAIL["floating_boundary"]["fixtures"]
    if len(calls) != fixtures_checked or any(n != 2 for n in calls.values()):
        raise ValueError("Expected one original and one traced power calculation for each boundary case.")
    record = {"fixtures": fixtures_checked, "power_calls": dict(calls), "geometric_weight_sha256": draws}
    (output.parent / "reference-weights.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                                                           encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
