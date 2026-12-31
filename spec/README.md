# Specification

The [target specification](target-spec.md) defines the ten DAC targets and their
acceptance tests. [DR-0001](decision-records/DR-0001-supply-and-unit-cell.md)
compares the 1.2 V and 3.3 V arrays and derives the unit-cell dimensions.
The table in the target specification marks each row RATIFIED or proposed.
CI runs [the static-yield tests](tests/test_static_yield_examples.py) on every
pull request. They check the zero-gradient planning score, the spread
sensitivity and the scorer regressions in §3. They do not check the other
gradient cases, the worked example or the binomial bounds.
CI also runs the [SFDR regression](tests/test_sfdr.py) for the delayed
switching ramps in §4.
The [skew tests](tests/test_skew_vectors.py) check the §1 vector coverage and a
synthetic RC case that passes on the required vectors but exceeds the limit on
another code change. They do not simulate the DAC.
The [settling tests](tests/test_settling.py) check the §1 differential output
error for a synthetic circuit that misses the 9 ns deadline on 448 ↔ 512.
DR-0001 ratifies the supply and device family.
[DR-0002](decision-records/DR-0002-unit-targets-and-macro-area.md) ratifies the
unit-cell impedance and source-spread rows and leaves macro area proposed. Ratification is recorded against the reviewed PR head.
