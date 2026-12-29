# Wall length: select a basis explicitly

Revit stores a location curve and draws the wall after its end joins. These
are not always equally long. A native location curve runs into its partners;
a cut-back line stops where it meets them, but the correct quantity depends
on the target exporter view. Upstream [RE-601](https://github.com/DrunkOnJava/rvt-rs/blob/1778255ea91bceffb3405e862195b1f26b11435e/reports/element-framing/RE-601-wall-lengths-by-layers.md)
and [RE-621](https://github.com/DrunkOnJava/rvt-rs/blob/1778255ea91bceffb3405e862195b1f26b11435e/reports/element-framing/RE-621-layered-walls-as-long-as-their-axis.md)
describe the distinction: most multilayer walls have a whole location line
in a Revit Reference View, versus a cut-back axis in Coordination/Design
Transfer Views. Some one-layer notched walls and exceptional multilayer
clean/cut cases do not follow the simple rule. The view and wall structure,
not the language of a property, decide the reference convention.

The fork retains the two named native observations in a takeoff sidecar when
its standard `Length` is missing. It does not silently equate them. To select
one for an estimating review, explicitly request its basis:

```sh
python bimcollect/select_wall_lengths.py quantities.json --basis location > location-review.json
python bimcollect/select_wall_lengths.py quantities.json --basis trimmed > trimmed-review.json
```

Use `location` for the original native whole curve and `trimmed` for the
native join-cut curve. The output is a separate review artifact, not IFC Qto.
It emits positive SI metres, unique native ElementId and IFC GUID, the exact
named evidence and `review_required: true`. It skips existing IFC Length
and lists refusals when the selected basis cannot be proved. It never chooses
a fallback, treats a record box as a native curve, or overwrites the original
report. A missing field remains missing in standard IFC. This is a choice
about estimating semantics, not a completeness increase.

On the M6 pinned concrete office comparison the upstream normal export
obtained 46 previously missing reference-matching lengths but 188 new
Reference View disagreements, 188 of which had a matching separate native
`Dimensions.Length` in the upstream export. It also lost 3 prior verified
lengths and added 223 footprints that were not present in that reference.
See [exact M6 probe aggregate](benchmark-results/M6-UPSTREAM-PROBE-AGGREGATE.json).
These counts explain why the fork does not merge the upstream quantity policy
or elevate a whole/trimmed candidate simply because one exporter uses it.
The older single-layer rectangular compatibility rule is distinct: where a
complete saved native solid confirms the body and the held dimensions, a
standard missing-only length and footprint can be corroborated without
selecting between ambiguous multilayer view conventions.

The selector was also run against the actual M6 public concrete office and
housing takeoff sidecars. Matches below use the same GUID/class and the
reference Qto's resolved SI metres, to 1% or 1e-5 m. All non-selected
choices remain unmodified in the source.

| Model | Previously missing standard Length | Location choices (reference matches / differs) | Trimmed choices (reference matches / differs) | Existing standard lengths untouched |
| --- | ---: | ---: | ---: | ---: |
| Office | 360 | 360 (323 / 37) | 99 (15 / 84) | 247 |
| Housing | 189 | 189 (159 / 30) | 18 (3 / 15) | 180 |

Both bases exist in 117 of those missing rows; 115 differ by over 1%.
A matching Reference View alone does not prove physical cut-back length;
these results show why the choice is explicit, not that any review choice
should become a standard Qto automatically.
