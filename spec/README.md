# Specification

The [target specification](target-spec.md) defines the ten DAC targets and their
acceptance tests. [DR-0001](decision-records/DR-0001-supply-and-unit-cell.md)
compares the 1.2 V and 3.3 V arrays and derives the unit-cell dimensions.
The table in the target specification marks each row RATIFIED or proposed.
CI runs the [seeded static-yield regressions](tests/test_static_yield_examples.py)
and [load-line and failure tests](tests/test_static_yield.py) on every pull
request. They cover the nine planning gradients, spread sensitivity, coupled
pin responses across an I–V breakpoint and the 20-draw failure limit.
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

## Scoring characterized site responses

At each PVT/reference point, stream 10,000 realized arrays through the
[static-yield scorer](static_yield.py). Each batch has axes
`(draw, P drop, M drop, selection, pin, active site)`. Give both pins' currents
in amperes for each selection, with P indexed by 0 and M by 1 on both axes.
Supply the strictly increasing pin-drop axes in volts. Site order is row-major
with dummy site 528 omitted (`ACTIVE_SITES`). Use the same device realization at
every voltage and for both selections within a draw. The scorer applies each
gradient to that batch before consuming the next one.

```python
from spec.static_yield import score_point

results = score_point(
    batches, p_drops=p_volts, m_drops=m_volts,
    nominal=nominal_selected_amps, coordinates=centered_xy_in_pitches,
    point=corner_and_reference, provenance=model_sampler_seeds_and_device_mapping,
)
records = [case.record() for case in results]
```

`nominal` has shape `(2, 1023)`. Supply the selected-site currents at zero
drop with mismatch disabled. Coordinates have shape `(1023, 2)` in the same
site order. Include the model revision, simulator or sampler version, seed(s)
and device-to-draw mapping in the provenance dictionary.

The scorer sums the per-site tables by code, splits each voltage-grid rectangle
along its low/low to high/high diagonal, and interpolates both pin currents
linearly on each triangle. It solves the two load equations on every triangle.
A code needs a unique in-range solution that is stable for the two equal pin
capacitors. At a shared edge or vertex, a trajectory can cross triangle
boundaries. The scorer checks the directions that stay on a ray through the
root, or the net contraction over a revolution when the trajectory rotates.
At every solution on an outer grid limit, including one whose incident faces
are all stable, trajectories must not leave the characterized voltages there.
When roundoff could decide grid membership (including for a rejected
candidate), whether a face is singular, the sign of the Jacobian's trace, or
whether two solutions differ, the draw is solved in exact rationals.
A masked or NaN measurement makes every code using that site and selection
unresolved.

The 0.5 LSB limit is inclusive. When the estimated roundoff from site sums,
load-line conditioning and endpoint arithmetic could change the verdict,
`score_point` repeats the sums, gradient, intersections and endpoint fits with
exact rationals derived from the supplied binary64 values. Case records report
peak magnitudes as floating-point numbers. For circuit qualification, validate
the grid resolution and reduced-model errors against loaded simulations as
specified in §2.

Each case record contains counts, verdict, and independent case-wide INL and
DNL peaks in absolute LSB. Each peak identifies its draw (zero-based), trace
and code. The worst scored draw has the largest of the six peak magnitudes,
with both its INL and DNL recorded. Unscored draws count as failures and each
has a `(draw, first failed code, reason)` entry.
