// Draft RFC-8 v2 multiscale + RFC-7 validation, using this repo's schemas/ (bundled at build time).
// Mirrors to_rfc8.check_extensions and add_rfc7.check_coordinates / check_builtin.
import Ajv2020 from "ajv/dist/2020";

const files = import.meta.globEager("../../schemas/*.json"); // ponytail: vite 2 API
const schemas = Object.fromEntries(Object.entries(files).map(([p, m]) => [p.split("/").pop(), m.default ?? m]));

export const isDraft = (ome) => ome?.type === "multiscale";

function* customTyped(x) {
  if (Array.isArray(x)) for (const v of x) yield* customTyped(v);
  else if (x && typeof x === "object") {
    if (String(x.type ?? "").includes("://") && !("ref" in x)) yield x; // a reference only names the type
    for (const v of Object.values(x)) yield* customTyped(v);
  }
}

export async function validateDraft(source, ome) {
  const ajv = new Ajv2020({ strict: false, allErrors: true });
  for (const s of Object.values(schemas)) ajv.addSchema(s);
  const errors = [];
  const node = ajv.getSchema(schemas["multiscale.json"].$id);
  if (!node(ome)) errors.push(...node.errors);

  // Custom (URI) types: listed in the manifest and valid against schemas/<extension name>.json
  const manifest = (ome.extensionManifest ?? []).map((m) => m.id);
  for (const t of customTyped(ome)) {
    const ext = manifest.find((i) => t.type.startsWith(i));
    if (!ext) {
      errors.push(`${t.type}: extension not listed in extensionManifest`);
      continue;
    }
    const file = `${ext.replace(/\/$/, "").split("/").pop()}.json`;
    const check = schemas[file] && ajv.getSchema(`${schemas[file].$id}#/$defs/${t.type.slice(ext.length)}`);
    if (!check) errors.push(`${t.type}: no schema in schemas/${file}`);
    else if (!check(t)) errors.push(...check.errors.map((e) => ({ trait: t.type, ...e })));
  }
  if (errors.length) return errors; // the rules below assume the shape is right

  const href = ome.data[0].path.href.replace(/^\.\//, "");
  const rsp = await fetch(`${source}/${href}/zarr.json`);
  if (!rsp.ok) return [`data[0]: cannot read ${href}/zarr.json (${rsp.status})`];
  return rules(ome, (await rsp.json()).shape);
}

function rules(ome, shape) {
  const errs = [];
  const [cs, ...others] = ome.coordinateSystems;
  if (others.some((c) => c.coordinates)) errs.push("coordinates MUST only appear in the multiscale's own coordinate system");
  if (cs.axes.length !== shape.length) errs.push(`${cs.axes.length} axes but data[0] has ${shape.length} dimensions`);
  // RFC-7 says referenced_axes holds axis names, but its examples use axis ids: accept both
  const keyed = (f) => Object.fromEntries(cs.axes.flatMap((a, i) => [[a.name, f(a, i)], [a.id ?? a.name, f(a, i)]]));
  const size = keyed((_, i) => shape[i]);
  const kind = keyed((a) => a.type);
  const hasChannelAxis = Object.values(kind).includes("channel");

  const declared = new Map(); // id -> type
  const declare = (id, type) => {
    if (declared.has(id)) errs.push(`duplicate id ${id}`);
    declared.set(id, type);
  };
  declare(ome.id, "multiscale");
  for (const c of ome.coordinateSystems) declare(c.id, "coordinate_system");

  for (const co of cs.coordinates ?? []) {
    const ax = co.referenced_axes;
    const where = `coordinates "${co.name ?? co.id}"`;
    declare(co.id, "coordinates");
    for (const a of ax) if (!(a in size)) errs.push(`${where}: no axis "${a}"`);
    if (co.elements) {
      const n = ax.reduce((p, a) => p * (size[a] ?? 1), 1);
      if (co.elements.length !== n) errs.push(`${where}: ${co.elements.length} elements, expected ${n}`);
      const want = ax.length === 1 && kind[ax[0]] === "channel" ? "channel" : "element";
      for (const e of co.elements) {
        declare(e.id, e.type);
        const ok = ax.length ? e.type === want : !(e.type === "channel" && hasChannelAxis);
        if (!ok) errs.push(`${where}: element ${e.name ?? e.id} cannot have type "${e.type}"`);
      }
    }
  }

  for (const t of customTyped(ome.traits ?? [])) if (t.id) declare(t.id, t.type); // others can reference these (e.g. ROI)
  for (const t of ome.traits ?? []) { // mock extension `intervals`
    if (!t.type.endsWith("/intervals")) continue;
    const [a] = t.referenced_axes;
    if (!(a in size)) errs.push(`intervals: no axis "${a}"`);
    for (const iv of t.intervals)
      if (!(iv.start < iv.stop && iv.stop <= size[a]))
        errs.push(`interval ${iv.name ?? iv.id} [${iv.start}, ${iv.stop}) outside axis ${a} (size ${size[a]})`);
  }

  // Full-form references anywhere in the traits resolve to an object of the same type.
  // ponytail: references with a path (other documents) are not followed
  const refs = (x) => (Array.isArray(x) ? x.flatMap(refs) : x && typeof x === "object"
    ? [...(typeof x.ref === "string" && typeof x.type === "string" && !x.path ? [x] : []), ...Object.values(x).flatMap(refs)] : []);
  for (const r of refs(ome.traits ?? []))
    if (declared.get(r.ref) !== r.type) errs.push(`reference ${r.ref} (type "${r.type}") does not resolve; readers ignore the entry or field holding it`);

  const channel = (r, where) => {
    if (typeof r === "object" && r.path) return null;
    const id = typeof r === "string" ? r : r.ref;
    if (declared.get(id) !== "channel") errs.push(`${where}: ${id} is not a channel`);
    return id;
  };
  for (const t of ome.traits ?? []) {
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
        const names = e.entities.map((x) => x.name);
        if (new Set(names).size !== names.length) errs.push(`biochemical_metadata ${id}: entity names MUST be unique`);
        for (const r of e.relationships ?? [])
          for (const n of [r.subject, r.object])
            if (!names.includes(n)) errs.push(`biochemical_metadata ${id}: relationship names unknown entity "${n}"`);
      }
    }
  }
  return errs;
}
