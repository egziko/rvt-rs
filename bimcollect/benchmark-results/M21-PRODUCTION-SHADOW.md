# M21 safe host integration milestone

Production goal: keep the incumbent conversion authoritative until the
native converter is qualified. The standalone host wrapper, admission gate,
wheel-locked staging recipe and test rollout contract are now implemented.
The gateway does not publish unqualified or research-only review output.
The empty policy admits no real input.

- 20 gate tests, 11 host protocol/lifecycle tests, 5 staging tests: all passed
  in the offline hash-locked Python dependency environment
  (IfcOpenShell 0.9.0.post1, NumPy 2.5.4).
- Final gate checked 12 public M20 ordinary outputs across Revit 2019–2027:
  all 12 correctly fell back, and both exact reviewed M20 files explicitly
  fell back as research-only, for 14/14 refusals, zero admitted.
  Self-consistency error count was zero; warnings, unsupported features,
  unproven geometry/quantities and lack of operator qualification are still
  reasons for refusal. This deliberately does not certify native accuracy.
- Independent review discovered and fixed false admission paths: inconsistent
  IFC body/occurrence/carried-by-parts counts, incomplete color identity
  coverage, mismatched BodySource evidence, wrong quantity dimensional units,
  and subprocess cleanup after PID reap. Tests prove these mutations refuse.
- Actual M21 intermediate native binary (normal flags only) and real RE1
  Mechanical public source: converter exit 0, gate exit 2, host wrapper exit
  2 even with admission requested; output absent, no staging leftovers.
- Hash-locked wheel installation succeeded offline. The Docker build recipe
  and explicit data-free staging context are tested at the script level;
  actual image build and deployment were not possible in this environment.

See [aggregate results](M21-PRODUCTION-SHADOW-PUBLIC-RESULTS.json),
[worker integration](../production/README.md), and
[production qualification goal](../production/PRODUCTION_GOAL.md).
No production or test server changes. No unsupported native output is
silently substituted for a trusted IFC.
