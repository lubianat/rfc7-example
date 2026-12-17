// Draft RFC-8 v3 multiscale + RFC-7 validation, using this repo's schemas/ (bundled at build time).
// Mirrors to_rfc8.check_extensions and add_rfc7.check_coordinates / check_builtin.
import Ajv2020 from "ajv/dist/2020";

const files = import.meta.globEager("../../schemas/*.json"); // ponytail: vite 2 API
const schemas = Object.fromEntries(Object.entries(files).map(([p, m]) => [p.split("/").pop(), m.default ?? m]));

// `ome` is the OME-Zarr envelope; RFC-8 v2 documents have the node fields directly on it
export const isDraft = (ome) => ome?.content?.type === "multiscale" || ome?.type === "multiscale";

function* objects(x) {
  if (!x || typeof x !== "object") return;
  if (!Array.isArray(x)) yield x;
  for (const v of Object.values(x)) yield* objects(v);
}

// [name, what its schema describes] of every custom type, and of every custom vocabulary value of RFC-7
function* custom(x) {
  for (const o of objects(x)) {
    if (String(o.type ?? "").includes("#")) yield [o.type, o];
    for (const k of ["role", "relation", "signal_type", "labeling"])
      for (const v of [o[k]].flat()) if (String(v).includes("#")) yield [v, v];
  }
}

export async function validateDraft(source, ome) {
  if (!ome.content) return ["This is an RFC-8 v2 document. This validator follows RFC-8 v3, which has the node in ome.content."];
  const ajv = new Ajv2020({ strict: false, allErrors: true });
  for (const s of Object.values(schemas)) ajv.addSchema(s);
  const errors = [];
  const envelope = ajv.getSchema(schemas["multiscale.json"].$id);
  if (!envelope(ome)) errors.push(...envelope.errors);

  // Custom types and values: listed in the manifest and valid against schemas/<extension name>.json
  const manifest = (ome.extension_manifest ?? []).map((m) => m.id);
  for (const [name, value] of custom([ome.content, ome.traits])) {
    const at = name.lastIndexOf("#");
    const ext = name.slice(0, at);
    if (!manifest.includes(ext)) {
      errors.push(`${name}: extension not listed in extension_manifest`);
      continue;
    }
    const file = `${ext.split("/").pop()}.json`;
    const check = schemas[file] && ajv.getSchema(`${schemas[file].$id}#/$defs/${name.slice(at + 1)}`);
    if (!check) errors.push(`${name}: no schema in schemas/${file}`);
    else if (!check(value)) errors.push(...check.errors.map((e) => ({ in: name, ...e })));
  }
  if (errors.length) return errors; // the rules below assume the shape is right

  const steps = ome.content.data[0].ref.steps;
  if (!steps.every((s) => ["relative", "zarr"].includes(s.type))) return ["data[0]: unsupported locator step"];
  const href = steps.map((s) => s.path).filter(Boolean).join("/");
  const rsp = await fetch(`${source}/${href}/zarr.json`);
  if (!rsp.ok) return [`data[0]: cannot read ${href}/zarr.json (${rsp.status})`];
  return rules(ome.content, (await rsp.json()).shape);
}

function rules(node, shape) {
  const errs = [];
  const declared = new Map(); // id -> type
  for (const o of objects(node)) {
    if (!("id" in o) || o.type === "id") continue; // an `id` locator step is not a declaration
    if (declared.has(o.id)) errs.push(`duplicate id ${o.id}`);
    declared.set(o.id, o.type);
  }
  const traits = node.traits ?? [];
  for (const t of new Set(traits.map((t) => t.type)))
    if (traits.filter((x) => x.type === t).length > 1) errs.push(`more than one trait of type ${t}`);

  // Locators end in a declaration of this document, or in a Zarr array.
  // ponytail: locators into other documents are not followed
  const target = (r) => (typeof r === "string" ? r : r.steps.length === 1 && r.steps[0].type === "id" ? r.steps[0].id : undefined);
  for (const o of objects(node))
    if (Array.isArray(o.steps) && target(o) && !declared.has(target(o))) errs.push(`locator: no object with id ${target(o)}`);

  const intrinsic = node.coordinate_transformations.filter((t) => target(t.input) === node.id).map((t) => target(t.output));
  const cs = node.coordinate_systems.find((c) => c.id === intrinsic[0]);
  if (intrinsic.length !== 1 || !cs) return [...errs, "exactly one transformation MUST go from the multiscale to one of its coordinate systems"];
  if (node.coordinate_systems.some((c) => c !== cs && c.coordinates)) errs.push("coordinates MUST only appear in the intrinsic coordinate system");
  if (cs.axes.length !== shape.length) errs.push(`${cs.axes.length} axes but data[0] has ${shape.length} dimensions`);
  const size = Object.fromEntries(cs.axes.map((a, i) => [a.name, shape[i]]));
  const kind = Object.fromEntries(cs.axes.map((a) => [a.name, a.type]));
  const hasChannelAxis = Object.values(kind).includes("channel");

  const listed = new Set();
  for (const co of cs.coordinates ?? []) {
    const ax = co.referenced_axes;
    const where = `coordinates "${co.name ?? co.id}"`;
    for (const a of ax) if (!(a in size)) errs.push(`${where}: no axis named "${a}"`);
    if (!co.elements) continue;
    const key = JSON.stringify([...ax].sort());
    if (listed.has(key)) errs.push(`${where}: another Coordinates object already lists the elements of these axes`);
    listed.add(key);
    const n = ax.reduce((p, a) => p * (size[a] ?? 1), 1);
    if (co.elements.length !== n) errs.push(`${where}: ${co.elements.length} elements, expected ${n}`);
    const want = ax.length === 1 && kind[ax[0]] === "channel" ? "channel" : "element";
    for (const e of co.elements) {
      const ok = ax.length ? e.type === want : !(e.type === "channel" && hasChannelAxis);
      if (!ok) errs.push(`${where}: element ${e.name ?? e.id} cannot have type "${e.type}"`);
    }
  }

  // mock extension `intervals`
  for (const iv of traits.find((t) => t.type.endsWith("#intervals"))?.intervals ?? [])
    if (!(iv.start < iv.stop && iv.stop <= size[iv.axis]))
      errs.push(`interval ${iv.name ?? iv.id} [${iv.start}, ${iv.stop}) outside axis ${iv.axis} (size ${size[iv.axis]})`);

  const channel = (r, where) => {
    const id = target(r);
    if (id && declared.get(id) !== "channel") errs.push(`${where}: ${id} is not a channel`);
    return id;
  };
  for (const t of traits) {
    if (t.type === "color_image") {
      const c = Object.entries(t.components).map(([k, r]) => channel(r, `color_image ${k}`));
      if (new Set(c).size !== 3) errs.push("color_image: components MUST be distinct channels");
    }
    if (t.type === "biochemical_metadata") {
      const seen = new Set();
      for (const e of t.channel_info) {
        const id = channel(e.channel, "biochemical_metadata");
        if (id && seen.has(id)) errs.push(`biochemical_metadata: channel ${id} in more than one entry`);
        seen.add(id);
        const names = (e.entities ?? []).map((x) => x.name);
        if (new Set(names).size !== names.length) errs.push(`biochemical_metadata ${id}: entity names MUST be unique`);
        for (const r of e.relationships ?? [])
          for (const n of [r.subject, r.object])
            if (!names.includes(n)) errs.push(`biochemical_metadata ${id}: relationship names unknown entity "${n}"`);
      }
    }
  }
  return errs;
}
