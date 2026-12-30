# M13 Hermite terminal source investigation (research only)

Exact public Nordic Office Concrete As-Built RVT/reference pair: source SHA-256
`747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906`, same-save native IFC
`b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382`.
The baseline export and native reference matched unique GlobalId/class/Tag for
both basins (1448650, 1764626) and the sink control (1824499). No model data is
stored here. No geometry or quantity production rule is enabled by this research.

Each basin selected 18 Hermite faces, of which three decoded directly and
15 were refused (nine disconnected model-space trim, four parameter-space
closure, two open/self-crossing trim polygons). Three decoded surfaces yielded
712, 2,500 and 2,146 triangles. Their worst sampled source-to-reference
surface errors were 0.34025, 0.198911 and 1.690811 mm: only the middle face
per basin meets the 0.3048 mm strict directed sample threshold. This is
not a face-to-face analytic bound or closure proof. Whole partial assembly
18,934 triangles per basin omitted 15 Hermite and 71 other selected faces;
maximum sampled directed differences were 3.95543 and 129.08662 mm. The
12-triangle control met both directions to numerical roundoff (3.47e-11 mm).
The ordinary partial basin mesh had 124 triangles and reverse difference
518.637 mm. Neither the standard partial output nor the exploratory
assembly constitutes a reliable complete visual body or closed solid.

A separate exact serialized graph pole diagnostic refused at a deeper loop
pointer; a candidate 99.0778% normalized UV jump with coincident midpoint
is not by itself evidence of a collapsed native isoparametric run. This
is a negative source witness. No Hermite pole logic, tolerance widening,
closure assertion, volume, area or exported Qto is enabled.

## Reproduction

Build `probe_m13_hermite_face_witness` in `rvt-probes` under the locked CI
profile from the M12 baseline. Disable all RVT_2085 experimental switches.
Run with the pinned public source and exact IDs above, piping local output
into the scorer:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m13_hermite_face_witness
env -u RVT_2085_HERMITE_RECOVERY -u RVT_2085_HERMITE_PERIMETER \
  -u RVT_2085_SHARED_PLANE_ANCHOR -u RVT_2085_SHARED_CHORD_SUBDIVISIONS \
  -u RVT_2085_NARROW_TRIM_STRIP \
  target/ci/examples/probe_m13_hermite_face_witness "$RVT" 1448650 1764626 1824499 \
  | python bimcollect/audit_m13_hermite_faces.py "$CHECKOUT" "$REF_IFC"
```

The separate `research/probe_m13_hermite_pole_witness.rs` can be copied into
`probes/examples/` and built the same way; run it against the exact public
root 1448650. It refuses the missing serialized pointer chain rather than
substitute a guessed relationship. Treat all local raw probe outputs as local.
