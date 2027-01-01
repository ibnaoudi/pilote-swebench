import sys

try:
    import numpy as np
    from astropy.modeling import models as m
    from astropy.modeling.separable import separability_matrix
except Exception as exc:
    print(f"SETUP ERROR: {exc}")
    sys.exit(2)

try:
    cm = m.Linear1D(10) & m.Linear1D(5)
    nested = m.Pix2Sky_TAN() & cm
    flat = m.Pix2Sky_TAN() & m.Linear1D(10) & m.Linear1D(5)

    expected_cm = np.array([
        [True, False],
        [False, True],
    ])
    expected_combined = np.array([
        [True, True, False, False],
        [True, True, False, False],
        [False, False, True, False],
        [False, False, False, True],
    ])

    actual_cm = separability_matrix(cm)
    actual_flat = separability_matrix(flat)
    actual_nested = separability_matrix(nested)

    if not np.array_equal(actual_cm, expected_cm):
        print("UNEXPECTED: separability_matrix(cm) did not match expected diagonal matrix")
        print(actual_cm)
        sys.exit(2)

    if not np.array_equal(actual_flat, expected_combined):
        print("UNEXPECTED: separability_matrix(flat) did not match expected matrix")
        print(actual_flat)
        sys.exit(2)

    if not np.array_equal(actual_nested, expected_combined):
        print("Nested matrix:")
        print(actual_nested)
        print("Expected matrix:")
        print(expected_combined)
        print("RESULT: BUG")
        sys.exit(1)

    nested_right_only = m.Linear1D(10) & cm
    expected_three_linear = np.array([
        [True, False, False],
        [False, True, False],
        [False, False, True],
    ])
    actual_three_linear = separability_matrix(nested_right_only)
    if not np.array_equal(actual_three_linear, expected_three_linear):
        print("Nested three-linear matrix:")
        print(actual_three_linear)
        print("Expected matrix:")
        print(expected_three_linear)
        print("RESULT: BUG")
        sys.exit(1)

    print("RESULT: OK")
    sys.exit(0)
except Exception as exc:
    print(f"UNEXPECTED ERROR: {exc}")
    sys.exit(2)
