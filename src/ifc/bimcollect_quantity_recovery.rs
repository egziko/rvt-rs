//! Opt-in, missing-only estimating quantity recovery. Native evidence is not
//! a license to replace any existing IFC quantity or manufacture a value.
use super::{
    IfcModel,
    bimcollect_takeoff::{NativeDimensionRead, NativeEvidence},
    entities::{IfcEntity, Property, PropertySet, PropertyValue},
    step_writer::{self, Placement},
};
use serde::Serialize;
use std::collections::BTreeMap;

const FT: f64 = 0.3048;

#[derive(Debug, Clone)]
pub(crate) struct Proposal {
    pub element: usize,
    pub qto_set: &'static str,
    pub field: &'static str,
    pub value: f64,
    pub unit: &'static str,
    pub method: &'static str,
}

#[derive(Debug, Clone, Serialize)]
pub struct RecoveryEntry {
    pub element_id: String,
    pub ifc_global_id: String,
    pub ifc_class: String,
    pub qto_set: &'static str,
    pub field: &'static str,
    pub value: f64,
    pub unit: &'static str,
    pub method: &'static str,
}

fn wall_length_proposals(model: &IfcModel, native: &NativeEvidence) -> Vec<Proposal> {
    const QTO: &str = "Qto_WallBaseQuantities";
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e
            && set.name == QTO
        {
            sets.entry(*element).or_default().push(set);
        }
    }
    let positive = |v: f64| v.is_finite() && v > 0.0;
    let agrees = |a: f64, b: f64| positive(a) && positive(b) && (a - b).abs() <= 0.005 * a.min(b);
    let mut proposals = Vec::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            ..
        } = e
        else {
            continue;
        };
        if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE") {
            continue;
        }
        let Ok(id) = tag.parse::<u32>() else { continue };
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {
            continue;
        };
        if set.properties.iter().any(|p| p.name == "Length") {
            continue;
        }
        let Some(alts) = native.get(&id) else {
            continue;
        };
        let unique = |name: &str| {
            let mut rows = alts.iter().filter(|a| {
                a.name == name && a.candidate_for == "Length" && a.quantity.unit == "m"
            });
            let v = rows.next()?.quantity.value;
            (rows.next().is_none() && positive(v)).then_some(v)
        };
        let curve = unique("wall_location_curve_length");
        let trimmed = unique("wall_join_trimmed_length");
        if let (Some(curve), Some(trimmed)) = (curve, trimmed)
            && agrees(curve, trimmed)
        {
            proposals.push(Proposal {
                element,
                qto_set: QTO,
                field: "Length",
                value: curve,
                unit: "m",
                method: "native_location_and_join_trimmed_consensus",
            });
            continue;
        }
        let one = |name: &str| {
            let mut rows = set.properties.iter().filter(|p| p.name == name);
            let p = rows.next()?;
            rows.next().is_none().then_some(&p.value)
        };
        let width = match one("Width") {
            Some(PropertyValue::PositiveLengthFeet(v) | PropertyValue::LengthFeet(v))
                if positive(*v) =>
            {
                *v
            }
            _ => continue,
        };
        let area = match one("GrossFootprintArea") {
            Some(PropertyValue::AreaSquareFeet(v)) if positive(*v) => *v,
            _ => continue,
        };
        // RE-252/292: the held footprint is the measured rectangular wall
        // plan, not box volume. Corroborate by an independently decoded curve.
        let from_footprint = area / width * FT;
        if positive(from_footprint)
            && [curve, trimmed]
                .into_iter()
                .flatten()
                .any(|v| agrees(from_footprint, v))
        {
            proposals.push(Proposal {
                element,
                qto_set: QTO,
                field: "Length",
                value: from_footprint,
                unit: "m",
                method: "confirmed_wall_footprint_width_native_length_agreement",
            });
        }
    }
    proposals
}

/// RE-388: derive a missing height from the original, closed, planar
/// native wall mesh, rather than a potentially uncut emitted box. Confirm the
/// full held set of measured side areas and volumes before admitting height.
/// Length remains ambiguous (RE-252); only a held rectangular footprint
/// verified by the mesh's own plan and type width can settle that ambiguity.
fn native_wall_mesh_proposals(model: &IfcModel) -> Vec<Proposal> {
    const QTO: &str = "Qto_WallBaseQuantities";
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e
            && set.name == QTO
        {
            sets.entry(*element).or_default().push(set);
        }
    }
    let positive = |v: f64| v.is_finite() && v > 0.;
    let agrees = |a: f64, b: f64| positive(a) && positive(b) && (a - b).abs() <= 0.001 * a.min(b);
    let mut proposals = Vec::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            representation_map_index: None,
            ..
        } = e
        else {
            continue;
        };
        if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE")
            || model.body_pieces.contains_key(&element)
        {
            continue;
        }
        let Ok(id) = tag.parse::<u32>() else { continue };
        let Some(
            [
                h,
                net,
                s_net,
                s_gross,
                plan_len,
                plan_width,
                plan_area,
                _,
                _,
            ],
        ) = model
            .native_wall_quantity_evidence
            .as_ref()
            .and_then(|e| e.get(&id))
            .copied()
        else {
            continue;
        };
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {
            continue;
        };
        let one = |name: &str| {
            let mut rows = set.properties.iter().filter(|p| p.name == name);
            let row = rows.next()?;
            rows.next().is_none().then_some(&row.value)
        };
        let volume = |name: &str| match one(name) {
            Some(PropertyValue::VolumeCubicFeet(v)) if positive(*v) => Some(*v),
            _ => None,
        };
        let area = |name: &str| match one(name) {
            Some(PropertyValue::AreaSquareFeet(v)) if positive(*v) => Some(*v),
            _ => None,
        };
        let width = match one("Width") {
            Some(PropertyValue::PositiveLengthFeet(v) | PropertyValue::LengthFeet(v))
                if positive(*v) =>
            {
                *v
            }
            _ => continue,
        };
        if !(volume("NetVolume").is_some_and(|v| agrees(v, net))
            && volume("GrossVolume").is_some_and(|v| agrees(v, s_gross * width))
            && area("NetSideArea").is_some_and(|v| agrees(v, s_net))
            && area("GrossSideArea").is_some_and(|v| agrees(v, s_gross)))
        {
            continue;
        }
        let missing = |name: &str| !set.properties.iter().any(|p| p.name == name);
        if missing("Height") && positive(h) {
            proposals.push(Proposal {
                element,
                qto_set: QTO,
                field: "Height",
                value: h * FT,
                unit: "m",
                method: "native_closed_wall_mesh_full_qto_agreement",
            });
        }
        if missing("Length")
            && let Some(footprint) = area("GrossFootprintArea")
            && agrees(plan_width, width)
            && agrees(plan_len * plan_width, plan_area)
            && agrees(footprint, plan_area)
            && agrees(footprint / width, plan_len)
        {
            proposals.push(Proposal {
                element,
                qto_set: QTO,
                field: "Length",
                value: footprint / width * FT,
                unit: "m",
                method: "native_wall_rectangular_plan_footprint_width_agreement",
            });
        }
    }
    proposals
}

/// RE-292/569: a held GrossFootprintArea on a one-layer rectangular native
/// wall body is its plan area, not a generic box estimate. Width and footprint
/// require a matching direct extrusion; a joined wall without that evidence
/// keeps both candidate lengths as review alternatives (RE-252).
fn native_wall_rectangle_proposals(model: &IfcModel) -> Vec<Proposal> {
    const QTO: &str = "Qto_WallBaseQuantities";
    if !matches!(model.global_ids.revit_version, Some(2024 | 2025)) {
        return Vec::new();
    }
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e
            && set.name == QTO
        {
            sets.entry(*element).or_default().push(set);
        }
    }
    let positive = |v: f64| v.is_finite() && v > 0.;
    let agrees = |a: f64, b: f64| positive(a) && positive(b) && (a - b).abs() <= 0.001 * a.min(b);
    let mut out = Vec::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(source),
            extrusion: Some(body),
            solid_shape: None,
            representation_map_index: None,
            ..
        } = e
        else {
            continue;
        };
        if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE")
            || model.body_pieces.contains_key(&element)
            || body.profile_override.is_some()
        {
            continue;
        }
        let Ok(id) = tag.parse::<u32>() else {
            continue;
        };
        if !model
            .element_layers
            .get(&id)
            .is_some_and(|layers| !layers.stacked && layers.layers.len() == 1)
        {
            continue;
        }
        let mut sources = source.properties.iter().filter(|p| p.name == "BodySource");
        let Some(Property {
            value: PropertyValue::Text(body_source),
            ..
        }) = sources.next()
        else {
            continue;
        };
        if sources.next().is_some()
            || !matches!(
                body_source.as_str(),
                crate::element_record_wall_joins::WALL_BODY_JOIN_TRIMMED
                    | super::export_content::WALL_CENTRELINE_BODY_SOURCE
            )
        {
            continue;
        }
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {
            continue;
        };
        let one = |name: &str| {
            let mut p = set.properties.iter().filter(|p| p.name == name);
            let value = &p.next()?.value;
            p.next().is_none().then_some(value)
        };
        let area = |name: &str| match one(name) {
            Some(PropertyValue::AreaSquareFeet(v)) if positive(*v) => Some(*v),
            _ => None,
        };
        let volume = |name: &str| match one(name) {
            Some(PropertyValue::VolumeCubicFeet(v)) if positive(*v) => Some(*v),
            _ => None,
        };
        let width = match one("Width") {
            Some(PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v))
                if positive(*v) =>
            {
                *v
            }
            _ => continue,
        };
        let Some(footprint) = area("GrossFootprintArea") else {
            continue;
        };
        let (a, b, h) = (body.width_feet, body.depth_feet, body.height_feet);
        let length = if agrees(a, width) {
            b
        } else if agrees(b, width) {
            a
        } else {
            continue;
        };
        if !agrees(a * b, footprint) || !agrees(length, footprint / width) {
            continue;
        }
        let missing = |name: &str| !set.properties.iter().any(|p| p.name == name);
        if missing("Length") {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field: "Length",
                value: footprint / width * FT,
                unit: "m",
                method: "native_direct_rectangle_held_footprint_width_consensus",
            });
        }
        // RE-257: an extrusion depth alone can be wrong. Require both existing
        // gross/net volumes to agree with the entire rectangle, both held
        // side areas to agree as well, and no explicit cut opening.
        if missing("Height")
            && !opened.contains(&element)
            && matches!((volume("GrossVolume"),volume("NetVolume")), (Some(gv),Some(nv)) if agrees(gv,footprint*h) && agrees(nv,footprint*h))
            && matches!((area("GrossSideArea"),area("NetSideArea")), (Some(ga),Some(na)) if agrees(ga,length*h) && agrees(na,length*h))
        {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field: "Height",
                value: h * FT,
                unit: "m",
                method: "native_direct_rectangle_held_volume_side_consensus",
            });
        }
    }
    out
}

// A bounded convex one-layer 45-degree mitre: a pair of parallel wall
// sides, one square end and one end whose axial reach is its thickness.
// Return its exact plan area and longer face's length in native feet.
fn one_layer_mitre_plan(points: &[(f64, f64)], width: f64) -> Option<(f64, f64)> {
    if points.len() != 4 || !width.is_finite() || width <= 0.0
        || points.iter().any(|&(x,y)| !x.is_finite() || !y.is_finite() || x.abs() > 1.0e5 || y.abs() > 1.0e5)
    {
        return None;
    }
    let eq = |a: f64, b: f64| (a-b).abs() <= 1e-8 * width.max(a.abs()).max(b.abs()).max(1.0);
    let mut signs = [false; 4];
    for i in 0..4 {
        let (a,b,c) = (points[i],points[(i+1)%4],points[(i+2)%4]);
        let cross = (b.0-a.0)*(c.1-b.1)-(b.1-a.1)*(c.0-b.0);
        if !cross.is_finite() || cross.abs() <= 1e-10 { return None; }
        signs[i] = cross > 0.0;
    }
    if signs.iter().any(|&s| s != signs[0]) { return None; }
    let mut result = None;
    for axis in [false,true] {
        let mut p: Vec<_> = points.iter().map(|&(x,y)| if axis {(y,x)} else {(x,y)}).collect();
        // Sort across the thickness, then along. Two points per side;
        // strict convexity above rules out a crossed wire.
        p.sort_by(|a,b| a.1.total_cmp(&b.1).then(a.0.total_cmp(&b.0)));
        if !(eq(p[0].1,p[1].1) && eq(p[2].1,p[3].1)
            && eq(p[2].1-p[0].1,width)) { continue; }
        if p[0].0 > p[1].0 {p.swap(0,1);}
        if p[2].0 > p[3].0 {p.swap(2,3);}
        let (l0,l1) = (p[1].0-p[0].0,p[3].0-p[2].0);
        if l0.min(l1) <= 1e-8 { continue; }
        let (d0,d1) = ((p[0].0-p[2].0).abs(),(p[1].0-p[3].0).abs());
        if !((eq(d0,0.0) && eq(d1,width)) || (eq(d1,0.0) && eq(d0,width))) {continue;}
        let area = width *(l0+l1)/2.0;
        if !area.is_finite() || area <= 0.0 || result.is_some() {return None;}
        result = Some((area,l0.max(l1)));
    }
    result
}

#[cfg(test)]
mod m54_one_layer_mitre_tests {
    use super::one_layer_mitre_plan;
    #[test]
    fn true_mitre_only() {
        let p = [(0.0,0.0),(5.0,0.0),(4.0,1.0),(0.0,1.0)];
        assert_eq!(one_layer_mitre_plan(&p,1.0),Some((4.5,5.0)));
        assert_eq!(one_layer_mitre_plan(&p.map(|(x,y)| (y,-x)),1.0),Some((4.5,5.0)));
        assert_eq!(one_layer_mitre_plan(&[p[3],p[2],p[1],p[0]],1.0),Some((4.5,5.0)));
        assert!(one_layer_mitre_plan(&[p[0],p[2],p[1],p[3]],1.0).is_none());
        assert!(one_layer_mitre_plan(&[(0.,0.),(5.,0.),(5.,1.),(0.,1.)],1.0).is_none());
        assert!(one_layer_mitre_plan(&[(0.,0.),(5.,0.),(3.,1.),(0.,1.)],1.0).is_none());
        assert!(one_layer_mitre_plan(&[(0.,0.),(5.,0.),(4.,1.),(1.,1.)],1.0).is_none());
        assert!(one_layer_mitre_plan(&p,2.0).is_none());
        assert!(one_layer_mitre_plan(&p,0.0).is_none());
        assert!(one_layer_mitre_plan(&[(0.,0.),(5.,0.),(f64::NAN,1.),(0.,1.)],1.0).is_none());
        assert!(one_layer_mitre_plan(&p[..3],1.0).is_none());
    }
}

pub(crate) type Native2025Mitres = BTreeMap<u32, [f64; 4]>;

/// Independent witness from the same decoded production wall owner's axis,
/// native type, miter reach and unmodified-body flags. A defaulted reach on
/// the square end is never trusted without explicit native axis endpoint and
/// exact record envelope agreement.
fn native_mitre_witness(w: &crate::walker::DecodedElement) -> Option<[f64; 4]> {
    use crate::{partition_schema_mvp as mvp, walker::InstanceField as F};
    if w.class != "Wall"
        || w.provenance.record_kind.as_deref() != Some("partition_element_record")
        || w.provenance.decoder.as_deref() != Some("partition_schema_mvp::element_category_record")
        || !w.meets_confidence(0.8)
        || !w.provenance.missing_required_fields.is_empty()
        || w.provenance.warnings.iter().any(|v| v != "level_binding_unresolved")
        || w.fields.len() > 512
    {
        return None;
    }
    let mut fields = BTreeMap::new();
    for (name, value) in &w.fields {
        if fields.insert(name.as_str(), value).is_some() {
            return None;
        }
    }
    let value = |name: &str| fields.get(name).copied();
    let float = |name: &str| match value(name)? {
        F::Float { value, size: 8 } if value.is_finite() => Some(*value),
        _ => None,
    };
    let text = |name: &str, expected: &str| matches!(value(name), Some(F::String(x)) if x == expected);
    let yes = |name: &str| matches!(value(name), Some(F::Bool(true)));
    let no = |name: &str| matches!(value(name), Some(F::Bool(false)));
    let Some(stream) = w.provenance.source_stream.as_deref() else {return None;};
    if !stream.starts_with("Partitions/")
        || !text("m_source_stream", stream)
        || !matches!(value("m_source_offset"), Some(F::Integer{value, ..}) if usize::try_from(*value).ok() == w.provenance.source_offset && w.provenance.source_offset.is_some())
        || !text("m_source", "partition_element_record")
        || !text("m_revit_class", "SWall")
        || !text("m_wall_body_source", "partition_element_record_join_trimmed")
        || !yes(mvp::WALL_UNCUT_FIELD)
        || !yes(mvp::WALL_WHOLE_FIELD)
        || !yes(mvp::WALL_TYPE_CONFIRMED_FIELD)
        || !no(mvp::WALL_TOP_JOINED_FIELD)
        || !no("m_wall_native_flipped")
        || !matches!(value(mvp::WALL_BOUNDED_FIELD),Some(F::Vector(v)) if v.is_empty())
    {
        return None;
    }
    // The measured source cohort has no competing joins, taper, arc,
    // profile/height modification, cut lists or partly read miter input.
    if ["m_wall_layer_heights","m_wall_exterior_face_angle","m_wall_axis_box_must_close",
          "m_wall_top_cutters","m_wall_top_pair_only","m_wall_base_cutters","m_wall_cut_by",
          "m_wall_end_joins_start","m_wall_end_joins_end"]
          .iter().any(|k|value(k).is_some())
        || fields.keys().any(|k| k.starts_with("m_wall_arc_") || k.starts_with("m_profile_")
            || k.starts_with("m_plan_profile_") || (k.starts_with("m_wall_join_")
                && *k != mvp::WALL_JOIN_LAYER_EDGE_REACH_FIELDS[0]))
    {
        return None;
    }
    // Both measured owners have exactly one explicit, symmetric start
    // miter with lengthwise side reach ±half thickness.
    let Some(F::Vector(reach))=value(mvp::WALL_JOIN_LAYER_EDGE_REACH_FIELDS[0]) else {return None;};
    let [F::Float{value:a,size:8},F::Float{value:b,size:8}]=reach.as_slice() else{return None;};
    let axis=mvp::wall_axis_from_fields(&w.fields)?;
    let ends=mvp::wall_layer_ends_from_fields(&w.fields)?;
    let box6=mvp::element_record_bbox(w)?;
    if ends.widths.len()!=1
        || axis.join_reach_feet.iter().any(Option::is_some)
        || ends.reach_feet[0].as_deref()!=Some(&[[*a,*b]][..])
        || ends.reach_feet[1].is_some()
    {
        return None;
    }
    let width=ends.widths[0];
    if !(width.is_finite() && width>0.0) {return None;}
    let eq=|x:f64,y:f64| x.is_finite() && y.is_finite() && (x-y).abs()<=1e-8*width.max(1.0);
    if !eq(width,axis.thickness_feet)
        || !eq(width,float("m_wall_thickness")?)
        || !eq(float("m_wall_trim_start")?,0.0) || !eq(float("m_wall_trim_end")?,0.0)
        || !eq(*a+*b,0.0) || !eq((*a-*b).abs(),width)
    {return None;}
    for k in mvp::WALL_AXIS_START_FIELDS.into_iter().chain(mvp::WALL_AXIS_END_FIELDS)
        .chain(mvp::WALL_EXTERIOR_FIELDS)
        .chain([mvp::WALL_TYPE_THICKNESS_FIELD,"m_locationX","m_locationY","m_locationZ","m_bboxWidth","m_bboxDepth","m_bboxHeight"])
    { float(k)?; }
    let d=[axis.end[0]-axis.start[0],axis.end[1]-axis.start[1]];
    let length=d[0].hypot(d[1]);
    if !length.is_finite() || length<=0.0 || !eq(length,float(mvp::WALL_CURVE_LENGTH_FIELD)?) {return None;}
    let along=[d[0]/length,d[1]/length];
    if !(eq(ends.exterior[0].hypot(ends.exterior[1]),1.0)
        && eq(along[0]*ends.exterior[0]+along[1]*ends.exterior[1],0.0)
        && (eq(along[0].abs(),1.0)||eq(along[1].abs(),1.0))
        && eq(along[0],float("m_wall_native_direction_x")?)
        && eq(along[1],float("m_wall_native_direction_y")?))
    {return None;}
    let start=[*a,*b]; let lengths=[length+*a,length+*b];
    if lengths.iter().any(|x|!x.is_finite()||*x<=0.0) {return None;}
    let mut low=[f64::INFINITY;2]; let mut high=[f64::NEG_INFINITY;2];
    for (j,reach) in start.into_iter().enumerate() {
        let sign=if j==0{1.0}else{-1.0};
        for t in [-reach,length] {
            for k in 0..2 {
                let p=axis.start[k]+along[k]*t+sign*ends.exterior[k]*width/2.0;
                low[k]=low[k].min(p); high[k]=high[k].max(p);
            }
        }
    }
    if !(eq(low[0],box6[0])&&eq(low[1],box6[1])&&eq(high[0],box6[3])&&eq(high[1],box6[4]))
    {return None;}
    let height=box6[5]-box6[2];
    if !height.is_finite()||height<=0.0 || !eq(height,float("m_bboxHeight")?) {return None;}
    Some([width*(lengths[0]+lengths[1])/2.0,lengths[0].max(lengths[1]),width,height])
}

/// Retain only unique exact native wall owners from the cached production
/// walk. A large/incomplete/unread input gets no new witness (existing
/// conversion and all unrelated recoveries remain unchanged).
pub(crate) fn collect_native_2025_mitres(
    elements: &[crate::walker::DecodedElement],
) -> Native2025Mitres {
    use std::collections::BTreeSet;
    if elements.len()>200_000 {return BTreeMap::new();}
    let mut seen=BTreeSet::new();
    let mut ambiguous=BTreeSet::new();
    let mut out=BTreeMap::new();
    for w in elements {
        let Some(id)=w.id.filter(|id|*id>0) else {continue;};
        if !seen.insert(id) {ambiguous.insert(id);}
        if let Some(witness)=native_mitre_witness(w) {
            out.insert(id,witness);
            if out.len()>1024 {return BTreeMap::new();}
        }
    }
    out.retain(|id,_|!ambiguous.contains(id));
    out
}

const MITRE_2025_METHOD: &str = "native_2025_one_layer_mitre_plan_full_qto_consensus";

// Measured Revit 2025 only: the source element's layer-join plan was
// reconstructed directly from its native axis and layer-end reaches.
// The reported gross footprint equals that plan, unlike the uncut
// longest-side-length times width used by GrossVolume. Do not admit an
// arbitrary polygon, a layer staircase, any opened/stacked/piece body,
// or a wall with a modified-height source. Do not replace existing Qto.
fn native_2025_mitre_footprint_proposals(model: &IfcModel, prior: &[Proposal], native: &Native2025Mitres) -> Vec<Proposal> {
    use super::entities::ProfileDef;
    use super::export_content::{ELEMENT_RECORD_PROPERTY_SET, WALL_LAYER_JOIN_BODY_SOURCE, WALL_LAYER_JOIN_HEIGHT_SOURCE_PROPERTY};
    const QTO: &str = "Qto_WallBaseQuantities";
    if model.global_ids.revit_version != Some(2025) || native.is_empty() {
        return Vec::new();
    }
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    let mut sets = BTreeMap::<usize,Vec<&PropertySet>>::new();
    for e in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e && set.name == QTO {
            sets.entry(*element).or_default().push(set);
        }
    }
    let positive = |v: f64| v.is_finite() && v > 0.0;
    let agrees = |a: f64,b: f64| positive(a) && positive(b) && (a-b).abs() <= 1e-8 * a.min(b).max(1.0);
    let mut out = Vec::new();
    for (element,e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement { ifc_type, type_guid: Some(tag), property_set: Some(source),
            extrusion: Some(body), solid_shape: None, representation_map_index: None, host_element_index: None, .. } = e else {continue;};
        if ifc_type != "IFCWALL" || source.name != ELEMENT_RECORD_PROPERTY_SET ||
            opened.contains(&element) || model.body_pieces.contains_key(&element) {continue;}
        let Ok(id) = tag.parse::<u32>() else {continue;};
        let Some(&[native_area,native_length,native_width,native_height]) = native.get(&id) else {continue;};
        let Some(&[mesh_height,mesh_net,mesh_net_side,mesh_gross_side,mesh_x,mesh_y,mesh_plan,_,_]) = model.native_wall_quantity_evidence.as_ref().and_then(|x|x.get(&id)) else {continue;};
        let Some(layers) = model.element_layers.get(&id) else {continue;};
        if layers.stacked || layers.layers.len() != 1 || !positive(layers.layers[0].width_feet) {continue;}
        let unique_source = |name: &str| {let mut p=source.properties.iter().filter(|p|p.name==name);
            let v=&p.next()?.value; p.next().is_none().then_some(v)};
        let is_text = |name: &str, wanted: &str| matches!(unique_source(name),Some(PropertyValue::Text(v)) if v==wanted);
        if !is_text("BodySource", WALL_LAYER_JOIN_BODY_SOURCE) ||
            !is_text("RevitClass", "SWall") || !is_text("ThicknessSource","wall_type_compound_structure") ||
            !matches!(unique_source("ProfileResolved"),Some(PropertyValue::Boolean(true))) ||
            !matches!(unique_source("ThicknessResolved"),Some(PropertyValue::Boolean(true))) ||
            source.properties.iter().any(|p| matches!(p.name.as_str(),"BodyHeightSource" | WALL_LAYER_JOIN_HEIGHT_SOURCE_PROPERTY))
        {continue;}
        let Some(ProfileDef::ArbitraryClosed{points}) = &body.profile_override else {continue;};
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {continue;};
        if set.properties.iter().any(|p|p.name=="GrossFootprintArea") {continue;}
        let one = |name: &str| {let mut p=set.properties.iter().filter(|p|p.name==name);
            let v=&p.next()?.value; p.next().is_none().then_some(v)};
        let len = |name: &str| match one(name) {Some(PropertyValue::LengthFeet(v)|PropertyValue::PositiveLengthFeet(v)) => Some(*v),_=>None};
        let area = |name: &str| match one(name) {Some(PropertyValue::AreaSquareFeet(v))=>Some(*v),_=>None};
        let volume = |name: &str| match one(name) {Some(PropertyValue::VolumeCubicFeet(v))=>Some(*v),_=>None};
        let (Some(w),Some(h),Some(ns),Some(gs),Some(nv),Some(gv)) =
            (len("Width"),len("Height"),area("NetSideArea"),area("GrossSideArea"),volume("NetVolume"),volume("GrossVolume")) else {continue;};
        // The two measured owners have no held Length. The prior native
        // plan/mesh consensus proves their longest face before apply() writes
        // it; require that exact independent proposal, not a guessed length
        // or any other recovery method.
        if set.properties.iter().any(|p| p.name=="Length") {continue;}
        let mut lengths = prior.iter().filter(|p| p.element==element && p.qto_set==QTO && p.field=="Length");
        let Some(length) = lengths.next() else {continue;};
        if lengths.next().is_some() || length.unit!="m" || length.method!="native_one_layer_plan_mesh_confirmed_length" {continue;}
        let l=length.value/FT;
        let Some((footprint,longest)) = one_layer_mitre_plan(points, w) else {continue;};
        let Some(PropertyValue::PositiveLengthFeet(thickness) | PropertyValue::LengthFeet(thickness)) = unique_source("Thickness") else {continue;};
        if !(agrees(footprint,native_area) && agrees(l,native_length) && agrees(w,native_width) && agrees(h,native_height)
            && agrees(mesh_height,h) && agrees(mesh_net,nv) && agrees(mesh_net_side,ns) && agrees(mesh_gross_side,gs)
            && agrees(mesh_plan,footprint) && agrees(mesh_x.min(mesh_y),w) && agrees(mesh_x.max(mesh_y),l)
            && agrees(w,layers.layers[0].width_feet) && agrees(w,*thickness)
            && agrees(h,body.height_feet) && agrees(l,longest)
            && agrees(ns,l*h) && agrees(gs,l*h) && agrees(nv,footprint*h) && agrees(gv,l*w*h)
            && footprint < l*w) {continue;}
        out.push(Proposal {element,qto_set: QTO,field:"GrossFootprintArea",value:footprint*FT*FT,unit:"m2",method:MITRE_2025_METHOD});
    }
    out
}

/// M6: recover a one-layer wall's plan length only with a measured
/// complete native solid and a held Height or GrossFootprintArea (RE-601).
/// For a complete native planar wall with a bounded tiny mesh gap, admit
/// only NetVolume, never a new side area or Height (RE-388/569).
fn native_wall_additional_proposals(model: &IfcModel) -> Vec<Proposal> {
    const QTO: &str = "Qto_WallBaseQuantities";
    let Some(evidence) = model.native_wall_quantity_evidence.as_ref() else {
        return Vec::new();
    };
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e
            && set.name == QTO
        {
            sets.entry(*element).or_default().push(set);
        }
    }
    let positive = |v: f64| v.is_finite() && v > 0.0;
    let mut out = Vec::new();
    for (element, entity) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            representation_map_index: None,
            ..
        } = entity
        else {
            continue;
        };
        if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE")
            || model.body_pieces.contains_key(&element)
        {
            continue;
        }
        let Ok(id) = tag.parse::<u32>() else { continue };
        let Some([_, mesh_net, _, _, _, _, _, length, bounded_net]) = evidence.get(&id).copied()
        else {
            continue;
        };
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {
            continue;
        };
        let one = |name: &str| {
            let mut p = set.properties.iter().filter(|p| p.name == name);
            let value = &p.next()?.value;
            p.next().is_none().then_some(value)
        };
        let missing = |name: &str| !set.properties.iter().any(|p| p.name == name);
        if !matches!(one("Width"), Some(PropertyValue::PositiveLengthFeet(v) | PropertyValue::LengthFeet(v)) if positive(*v))
        {
            continue;
        }
        if positive(length)
            && missing("Length")
            && (matches!(one("Height"), Some(PropertyValue::PositiveLengthFeet(v) | PropertyValue::LengthFeet(v)) if positive(*v))
                || matches!(one("GrossFootprintArea"), Some(PropertyValue::AreaSquareFeet(v)) if positive(*v)))
            && matches!(one("NetVolume"), Some(PropertyValue::VolumeCubicFeet(v)) if positive(*v) && (v-mesh_net).abs() <= 0.001 * mesh_net.min(*v))
        {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field: "Length",
                value: length * FT,
                unit: "m",
                method: "native_one_layer_plan_mesh_confirmed_length",
            });
        }
        if positive(bounded_net) && missing("NetVolume") {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field: "NetVolume",
                value: bounded_net * FT * FT * FT,
                unit: "m3",
                method: "native_flat_wall_mesh_bounded_gap_volume",
            });
        }
    }
    out
}

/// Opt-in legacy wall source proof, on an independent selected-ID mesh pass.
/// Keep the normal geometry and all ordinary graphics options untouched.
/// The measured release cohort consists of own one-layer rectangular walls;
/// bound unsuccessful work rather than guess unsupported dimensions.
fn collect_legacy_wall_quantity_evidence(
    rf: &mut crate::RevitFile,
    model: &mut IfcModel,
) -> BTreeMap<u32, [f64; 3]> {
    use crate::research::native_quantity_auxiliary_faces::AuxiliaryKind;
    use std::collections::{BTreeMap, BTreeSet};
    let Some(release @ (2019 | 2020)) = model.global_ids.revit_version else {
        return BTreeMap::new();
    };
    if model.native_wall_quantity_evidence.is_none() {
        return BTreeMap::new();
    }
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    let categories = rf.walked_builtin_categories();
    let mut tagged = BTreeMap::<u32, Vec<usize>>::new();
    let mut qtos = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for (i, entity) in model.entities.iter().enumerate() {
        if let IfcEntity::BuildingElement {
            type_guid: Some(tag),
            ..
        } = entity
            && let Ok(id) = tag.parse::<u32>()
        {
            tagged.entry(id).or_default().push(i);
        }
        if let IfcEntity::ElementPropertySet { element, set } = entity
            && set.name == "Qto_WallBaseQuantities"
        {
            qtos.entry(*element).or_default().push(set);
        }
    }
    let mut candidates = BTreeMap::<u32, usize>::new();
    for (id, indices) in tagged {
        let [index] = indices.as_slice() else {
            continue;
        };
        if opened.contains(index) || model.body_pieces.contains_key(index) {
            continue;
        }
        if categories.get(&id).copied().flatten()
            != Some(crate::partition_element_records::OST_WALLS)
        {
            continue;
        }
        let IfcEntity::BuildingElement {
            ifc_type,
            extrusion: Some(body),
            solid_shape: None,
            representation_map_index: None,
            property_set: Some(set),
            ..
        } = &model.entities[*index]
        else {
            continue;
        };
        if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE")
            || body.profile_override.is_some()
        {
            continue;
        }
        let mut class = set.properties.iter().filter(|p| p.name == "RevitClass");
        if !matches!(class.next().map(|p| &p.value), Some(PropertyValue::Text(c)) if c == "SWall")
            || class.next().is_some()
        {
            continue;
        }
        let Some(layers) = model.element_layers.get(&id) else {
            continue;
        };
        if layers.stacked || layers.layers.len() != 1 {
            continue;
        }
        let Some([qto]) = qtos.get(index).map(Vec::as_slice) else {
            continue;
        };
        let fields = [
            "Length",
            "GrossFootprintArea",
            "GrossSideArea",
            "GrossVolume",
        ];
        if !fields[..if release == 2019 { 4 } else { 2 }]
            .iter()
            .any(|field| !qto.properties.iter().any(|p| p.name == *field))
        {
            continue;
        }
        candidates.insert(id, *index);
        if candidates.len() > 256 {
            return BTreeMap::new();
        }
    }
    // Bound the extraordinary late independent scan: no arbitrary partial
    // subset of large candidate cohorts is treated as complete.
    if candidates.is_empty() {
        return BTreeMap::new();
    }
    let options = crate::native_document::Options {
        releases: 2019..=2020,
        selected_ids: candidates.keys().map(|&id| u64::from(id)).collect(),
        max_graph_values: crate::native_saved_scene::GRAPH_VALUES,
        max_graph_objects: 1_000_000,
        ..Default::default()
    };
    let mut values = BTreeMap::new();
    let mut mitres = BTreeMap::new();
    let mut seen = BTreeSet::new();
    let result = crate::native_saved_scene::extract_in_batches_with_recovery(
        rf,
        &options,
        3,
        &crate::control::WalkerControl::default(),
        None,
        crate::native_saved_scene::BatchPass {
            quantity_auxiliary: Some((release, AuxiliaryKind::LegacyWallEnd)),
            ..Default::default()
        },
        |element| {
            let Ok(id) = u32::try_from(element.identity.element_id) else {
                return Ok(());
            };
            if !seen.insert(id) {
                values.remove(&id);
                mitres.remove(&id);
                return Ok(());
            }
            if let Some(index) = candidates.get(&id)
                && let Some(proof) = super::bimcollect_legacy_wall_recovery::read_native_plan(
                    model,
                    *index,
                    id,
                    &element.meshes,
                    false,
                )
            {
                values.insert(id, proof);
            } else if let Some(index) = candidates.get(&id)
                && let Some(proof) = super::bimcollect_legacy_wall_recovery::read_native_mitre(
                    model,
                    *index,
                    id,
                    &element.meshes,
                    false,
                )
            {
                mitres.insert(id, proof);
            }
            Ok(())
        },
    );
    if result.is_ok()
        && let Some(evidence) = model.native_wall_quantity_evidence.as_mut()
    {
        for (id, proof) in values {
            evidence.entry(id).or_insert(proof);
        }
        return mitres;
    }
    BTreeMap::new()
}

pub(crate) fn recover(
    rf: &mut crate::RevitFile,
    model: &mut IfcModel,
    native: &NativeEvidence,
    dimensions: &NativeDimensionRead,
    extra: Vec<Proposal>,
    native_mitres: &Native2025Mitres,
) -> Vec<RecoveryEntry> {
    let mut proposals = wall_length_proposals(model, native);
    // Independently source-qualified modern slab proposals were planned
    // before final diagnostics; preserve the same missing-only apply gate.
    proposals.extend(extra);
    proposals.extend(
        super::saved_meshes::native_mullion_section_proposals(rf, model)
            .into_iter()
            .map(|(element, area)| Proposal {
                element,
                qto_set: "Qto_MemberBaseQuantities",
                field: "CrossSectionArea",
                value: area * FT * FT,
                unit: "m2",
                method: "native_saved_mesh_projected_end_planes",
            }),
    );
    proposals.extend(
        super::saved_meshes::native_mullion_surface_proposals(rf, model)
            .into_iter()
            .map(|(element, area)| Proposal {
                element,
                qto_set: "Qto_MemberBaseQuantities",
                field: "NetSurfaceArea",
                value: area * FT * FT,
                unit: "m2",
                method: "native_closed_mullion_recovered_kept_end_surface",
            }),
    );
    for (element, area, extra) in super::saved_meshes::native_stringer_section_proposals(rf, model)
    {
        proposals.push(Proposal {
            element,
            qto_set: "Qto_MemberBaseQuantities",
            field: "CrossSectionArea",
            value: area * FT * FT,
            unit: "m2",
            method: "native_stair_support_host_run_projected_end_planes",
        });
        if let Some(prism) = extra {
            for (field, value, unit) in [
                ("OuterSurfaceArea", prism.outer_surface_area * FT * FT, "m2"),
                ("GrossSurfaceArea", prism.surface_area * FT * FT, "m2"),
                ("NetSurfaceArea", prism.surface_area * FT * FT, "m2"),
                ("GrossVolume", prism.volume * FT * FT * FT, "m3"),
            ] {
                proposals.push(Proposal {
                    element,
                    qto_set: "Qto_MemberBaseQuantities",
                    field,
                    value,
                    unit,
                    method: "native_stair_support_closed_right_prism_volume_confirmed",
                });
            }
        }
    }
    proposals.extend(super::saved_meshes::propose_wall_quantities(model));
    proposals.extend(super::saved_meshes::propose_2022_wall_quantities(rf, model));
    let existing: std::collections::BTreeSet<_> =
        proposals.iter().map(|p| (p.element, p.field)).collect();
    proposals.extend(
        native_wall_mesh_proposals(model)
            .into_iter()
            .filter(|p| !existing.contains(&(p.element, p.field))),
    );
    let existing: std::collections::BTreeSet<_> =
        proposals.iter().map(|p| (p.element, p.field)).collect();
    proposals.extend(
        native_wall_rectangle_proposals(model)
            .into_iter()
            .filter(|p| !existing.contains(&(p.element, p.field))),
    );
    let existing: std::collections::BTreeSet<_> =
        proposals.iter().map(|p| (p.element, p.field)).collect();
    proposals.extend(
        native_wall_additional_proposals(model)
            .into_iter()
            .filter(|p| !existing.contains(&(p.element, p.field))),
    );
    let existing: std::collections::BTreeSet<_> =
        proposals.iter().map(|p| (p.element, p.field)).collect();
    let mitres = collect_legacy_wall_quantity_evidence(rf, model);
    proposals.extend(
        super::bimcollect_legacy_wall_recovery::propose(model)
            .into_iter()
            .filter(|p| !existing.contains(&(p.element, p.field))),
    );
    let existing: std::collections::BTreeSet<_> =
        proposals.iter().map(|p| (p.element, p.field)).collect();
    proposals.extend(
        super::bimcollect_legacy_wall_recovery::propose_mitre(model, &mitres)
            .into_iter()
            .filter(|p| !existing.contains(&(p.element, p.field))),
    );
    let existing: std::collections::BTreeSet<_> = proposals.iter().map(|p| (p.element, p.field)).collect();
    let mitre_footprints = if rf.unread_streams().is_empty() && rf.budget_stops().is_empty() {
        native_2025_mitre_footprint_proposals(model, &proposals, native_mitres)
    } else { Vec::new() };
    proposals.extend(mitre_footprints.into_iter().filter(|p| !existing.contains(&(p.element,p.field))));
    // Additional proposal producers are independent and do not write IFC.
    proposals.extend(super::bimcollect_opening_slab_recovery::propose(
        rf,
        model,
        dimensions,
        native,
        model.global_ids.revit_version.unwrap_or(0),
    ));
    proposals.extend(super::bimcollect_space_recovery::propose(rf, model));
    let existing: std::collections::BTreeSet<_> = proposals
        .iter()
        .map(|p| (p.element, p.qto_set, p.field))
        .collect();
    proposals.extend(
        super::bimcollect_covering_recovery::propose(model, native)
            .into_iter()
            .filter(|p| !existing.contains(&(p.element, p.qto_set, p.field))),
    );

    proposals.extend(super::bimcollect_railing_recovery::propose(rf, model));
    proposals.extend(super::bimcollect_rebated_frame_recovery::propose(
        model, dimensions,
    ));
    proposals.extend(super::bimcollect_panel_door_recovery::propose(
        rf, model, dimensions,
    ));
    proposals.extend(super::bimcollect_proxy_recovery::propose(model));
    proposals.extend(super::m57_roof_projected::propose(rf, model));
    apply(model, proposals)
}

fn property_for(p: &Proposal) -> Option<Property> {
    // Positive, finite, representable by the writer's six-decimal SI format.
    if !p.value.is_finite() || p.value < 5.1e-7 {
        return None;
    }
    let value = match p.unit {
        "m" => PropertyValue::LengthFeet(p.value / FT),
        "m2" => PropertyValue::AreaSquareFeet(p.value / (FT * FT)),
        "m3" => PropertyValue::VolumeCubicFeet(p.value / (FT * FT * FT)),
        _ => return None,
    };
    Some(Property {
        name: p.field.into(),
        value,
    })
}

fn allowed(class: &str, p: &Proposal) -> bool {
    match (class, p.qto_set, p.field, p.unit) {
        ("IFCWALL" | "IFCWALLSTANDARDCASE", "Qto_WallBaseQuantities", "Length" | "Height", "m") => {
            true
        }
        ("IFCWALL" | "IFCWALLSTANDARDCASE", "Qto_WallBaseQuantities", "NetVolume", "m3") => true,
        (
            "IFCWALL" | "IFCWALLSTANDARDCASE",
            "Qto_WallBaseQuantities",
            "GrossFootprintArea",
            "m2",
        ) => {
            p.method == "legacy_wall_native_closed_rectangle_plan_confirmed"
                || p.method == super::bimcollect_legacy_wall_recovery::MITRE_METHOD
                || p.method == MITRE_2025_METHOD
        }
        ("IFCWALL" | "IFCWALLSTANDARDCASE", "Qto_WallBaseQuantities", "GrossVolume", "m3") => {
            p.method == "legacy_wall_native_closed_rectangle_plan_confirmed"
                || p.method == super::bimcollect_legacy_wall_recovery::MITRE_METHOD
        }
        ("IFCWALL" | "IFCWALLSTANDARDCASE", "Qto_WallBaseQuantities", "GrossSideArea", "m2") => {
            p.method == "legacy_wall_native_closed_rectangle_plan_confirmed"
        }
        (
            "IFCMEMBER",
            "Qto_MemberBaseQuantities",
            "CrossSectionArea" | "OuterSurfaceArea" | "GrossSurfaceArea" | "NetSurfaceArea",
            "m2",
        )
        | ("IFCMEMBER", "Qto_MemberBaseQuantities", "GrossVolume", "m3") => true,
        ("IFCDOOR", "Qto_DoorBaseQuantities", "Width" | "Height", "m")
        | ("IFCWINDOW", "Qto_WindowBaseQuantities", "Width" | "Height", "m")
        | ("IFCDOOR", "Qto_DoorBaseQuantities", "Area", "m2")
        | ("IFCWINDOW", "Qto_WindowBaseQuantities", "Area", "m2") => true,
        ("IFCDOOR", "Qto_DoorBaseQuantities", "Perimeter", "m") => {
            p.method == super::bimcollect_opening_slab_recovery::LEGACY_OPENING_PERIMETER
        }
        ("IFCWINDOW", "Qto_WindowBaseQuantities", "Perimeter", "m") => {
            matches!(p.method,
                super::bimcollect_opening_slab_recovery::LEGACY_OPENING_PERIMETER
                | super::bimcollect_opening_slab_recovery::WINDOW_2027_PERIMETER)
        }
        ("IFCSLAB", "Qto_SlabBaseQuantities", "NetVolume" | "GrossVolume", "m3")
        | ("IFCSLAB", "Qto_SlabBaseQuantities", "Width" | "Depth" | "Perimeter" | "Length", "m") => {
            true
        }
        ("IFCSLAB", "Qto_SlabBaseQuantities", "GrossArea", "m2") => true,
        ("IFCROOF", "Qto_RoofBaseQuantities", "ProjectedArea", "m2") => {
            p.method == super::m57_roof_projected::METHOD
        }
        ("IFCROOF", "Qto_RoofBaseQuantities", "NetArea", "m2") => {
            p.method == super::m57_roof_projected::NET_METHOD
        }
        ("IFCSLAB", "Qto_SlabBaseQuantities", "NetArea", "m2") => {
            p.method == super::m34_modern_slab_recovery::METHOD
        }
        ("IFCCOVERING", "Qto_CoveringBaseQuantities", "Width", "m")
        | ("IFCCOVERING", "Qto_CoveringBaseQuantities", "GrossArea", "m2")
        | ("IFCSPACE", "Qto_SpaceBaseQuantities", "NetVolume" | "GrossVolume", "m3")
        | ("IFCSPACE", "Qto_SpaceBaseQuantities", "Height", "m")
        | (
            "IFCSPACE",
            "Qto_SpaceBaseQuantities",
            "GrossFloorArea" | "NetFloorArea" | "GrossCeilingArea",
            "m2",
        )
        | ("IFCRAILING", "Qto_RailingBaseQuantities", "Length", "m")
        | (
            "IFCBUILDINGELEMENTPROXY",
            "Qto_BuildingElementProxyQuantities",
            "NetSurfaceArea",
            "m2",
        ) => true,
        _ => false,
    }
}

fn apply(model: &mut IfcModel, proposals: Vec<Proposal>) -> Vec<RecoveryEntry> {
    if proposals.is_empty() {
        return Vec::new();
    }
    let placements = step_writer::placements(model);
    let guids = step_writer::element_global_ids(model);
    let mut counts = BTreeMap::<String, usize>::new();
    let mut sets = BTreeMap::<(usize, String), Vec<usize>>::new();
    for (i, entity) in model.entities.iter().enumerate() {
        match entity {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } => {
                *counts.entry(tag.clone()).or_default() += 1;
            }
            IfcEntity::ElementPropertySet { element, set } => {
                sets.entry((*element, set.name.clone()))
                    .or_default()
                    .push(i);
            }
            _ => {}
        }
    }
    let mut grouped = BTreeMap::<(usize, &'static str, &'static str), Vec<Proposal>>::new();
    for p in proposals {
        grouped
            .entry((p.element, p.qto_set, p.field))
            .or_default()
            .push(p);
    }
    let mut recovered = Vec::new();
    for (_, mut rows) in grouped {
        // Refuse competing evidence, even if the values round identically.
        if rows.len() != 1 {
            continue;
        }
        let p = rows.pop().unwrap();
        let Some(IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set,
            ..
        }) = model.entities.get(p.element)
        else {
            continue;
        };
        if !matches!(
            placements.get(p.element),
            Some(Some(
                Placement::InSpace(_)
                    | Placement::PartOf(_)
                    | Placement::OnStorey(_)
                    | Placement::InBuilding
            ))
        ) || tag.parse::<u32>().ok().filter(|n| *n > 0).is_none()
            || !(counts.get(tag) == Some(&1)
                || p.method == super::bimcollect_covering_recovery::FOLDED_METHOD
                    && super::bimcollect_covering_recovery::folded_root_width(
                        model,
                        &placements,
                        p.element,
                        tag,
                        counts.get(tag).copied().unwrap_or(0),
                    )
                    .is_some_and(|v| v == p.value))
            || !allowed(ifc_type, &p)
        {
            continue;
        }
        let Some(guid) = guids.get(p.element).and_then(|g| g.clone()) else {
            continue;
        };
        let key = (p.element, p.qto_set.to_string());
        // Multiple sets with the same name are ambiguous. Never add a
        // duplicate value or overwrite an existing (even invalid) value.
        if property_set.as_ref().is_some_and(|s| s.name == p.qto_set) {
            continue;
        }
        let held = sets.get(&key);
        if held.is_some_and(|v| v.len() != 1) {
            continue;
        }
        let position = held.and_then(|v| v.first()).copied();
        if let Some(pos) = position {
            let Some(IfcEntity::ElementPropertySet { set, .. }) = model.entities.get(pos) else {
                continue;
            };
            if set.properties.iter().any(|q| q.name == p.field) {
                continue;
            }
        }
        let Some(property) = property_for(&p) else {
            continue;
        };
        let entry = RecoveryEntry {
            element_id: tag.clone(),
            ifc_global_id: guid,
            ifc_class: ifc_type.clone(),
            qto_set: p.qto_set,
            field: p.field,
            value: p.value,
            unit: p.unit,
            method: p.method,
        };
        match position {
            Some(pos) => {
                if let Some(IfcEntity::ElementPropertySet { set, .. }) = model.entities.get_mut(pos)
                {
                    set.properties.push(property);
                } else {
                    continue;
                }
            }
            None => {
                sets.insert(key, vec![model.entities.len()]);
                model.entities.push(IfcEntity::ElementPropertySet {
                    element: p.element,
                    set: PropertySet {
                        name: p.qto_set.into(),
                        properties: vec![property],
                    },
                });
            }
        }
        recovered.push(entry);
    }
    recovered
}

/// Physical review evidence where a particular Revit exporter may omit or
/// name a quantity differently. Never written into the standard IFC Qto.
pub(crate) fn supplemental(model: &IfcModel) -> Vec<RecoveryEntry> {
    use super::entities::ProfileDef;
    let placements = step_writer::placements(model);
    let guids = step_writer::element_global_ids(model);
    let mut tags = BTreeMap::<&str, usize>::new();
    let mut sets = BTreeMap::<(usize, &str), Vec<&PropertySet>>::new();
    for e in &model.entities {
        match e {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } => {
                *tags.entry(tag.as_str()).or_default() += 1;
            }
            IfcEntity::ElementPropertySet { element, set } => {
                sets.entry((*element, set.name.as_str()))
                    .or_default()
                    .push(set);
            }
            _ => {}
        }
    }
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    let mut out = Vec::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(set),
            extrusion,
            solid_shape,
            representation_map_index,
            ..
        } = e
        else {
            continue;
        };
        if tags.get(tag.as_str()) != Some(&1)
            || !matches!(
                placements.get(element),
                Some(Some(
                    Placement::InSpace(_)
                        | Placement::PartOf(_)
                        | Placement::OnStorey(_)
                        | Placement::InBuilding
                ))
            )
        {
            continue;
        }
        let Some(guid) = guids.get(element).and_then(|v| v.as_ref()) else {
            continue;
        };
        let text = |name: &str| {
            set.properties.iter().find_map(|p| match &p.value {
                PropertyValue::Text(s) if p.name == name => Some(s.as_str()),
                _ => None,
            })
        };
        let mut push = |qto_set: &'static str,
                        field: &'static str,
                        value: f64,
                        unit: &'static str,
                        method: &'static str| {
            if !value.is_finite() || value <= 0. || set.name == qto_set {
                return;
            }
            if sets
                .get(&(element, qto_set))
                .is_some_and(|s| s.len() != 1 || s[0].properties.iter().any(|p| p.name == field))
            {
                return;
            }
            out.push(RecoveryEntry {
                element_id: tag.clone(),
                ifc_global_id: guid.clone(),
                ifc_class: ifc_type.clone(),
                qto_set,
                field,
                value,
                unit,
                method,
            });
        };
        if ifc_type == "IFCCOVERING" {
            let Some(class) = text("RevitClass").filter(|c| matches!(*c, "Ceiling" | "Wall"))
            else {
                continue;
            };
            let Some(layers) = tag
                .parse::<u32>()
                .ok()
                .and_then(|id| model.element_layers.get(&id))
            else {
                continue;
            };
            if layers.stacked != (class == "Ceiling")
                || layers.layers.is_empty()
                || !layers
                    .layers
                    .iter()
                    .all(|l| l.width_feet.is_finite() && l.width_feet > 0.)
            {
                continue;
            }
            let width = layers.layers.iter().map(|l| l.width_feet).sum::<f64>();
            push(
                "Qto_CoveringBaseQuantities",
                "Width",
                width * FT,
                "m",
                "native_placed_layer_thickness_review",
            );
        } else if ifc_type == "IFCSPACE"
            && text("SpaceKind") == Some("room")
            && text("SpaceOutlineSource") == Some("stored_solid")
            && solid_shape.is_none()
            && representation_map_index.is_none()
            && !model.body_pieces.contains_key(&element)
            && !opened.contains(&element)
        {
            let Some(body) = extrusion.as_ref() else {
                continue;
            };
            let Some(ProfileDef::ArbitraryClosed { points }) = &body.profile_override else {
                continue;
            };
            if points.len() < 3
                || !body.height_feet.is_finite()
                || body.height_feet <= 0.
                || !points.iter().all(|(x, y)| x.is_finite() && y.is_finite())
            {
                continue;
            }
            let area = super::from_decoded::polygon_area_sqft(points);
            let volume = area * body.height_feet;
            let Some([qto]) = sets
                .get(&(element, "Qto_SpaceBaseQuantities"))
                .map(Vec::as_slice)
            else {
                continue;
            };
            let mut nv = qto.properties.iter().filter_map(|p| match &p.value {
                PropertyValue::VolumeCubicFeet(v) if p.name == "NetVolume" => Some(*v),
                _ => None,
            });
            let Some(net) = nv.next() else {
                continue;
            };
            if nv.next().is_some()
                || !volume.is_finite()
                || volume <= 0.
                || !net.is_finite()
                || net <= 0.
                || (volume - net).abs() > 0.005 * volume.min(net)
            {
                continue;
            }
            push(
                "Qto_SpaceBaseQuantities",
                "GrossVolume",
                volume * FT * FT * FT,
                "m3",
                "unvoided_native_room_prism_net_volume_consensus_review",
            );
            for field in ["GrossFloorArea", "NetFloorArea", "GrossCeilingArea"] {
                push(
                    "Qto_SpaceBaseQuantities",
                    field,
                    area * FT * FT,
                    "m2",
                    "unvoided_native_room_prism_outline_area_review",
                );
            }
        }
    }
    out
}
