export function slugify(text) {
  return String(text)
    .replace(/ł/g, "l")
    .replace(/Ł/g, "L")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function countySlug(city) {
  if (city.powiat_rights) return slugify(city.name);
  return slugify(String(city.powiat_name ?? "").replace(/^powiat /, ""));
}

export function countySlugs(cities, states) {
  const rows = cities.filter((c) => c.tier === "city");
  const groups = new Map();
  for (const city of rows) {
    const slug = countySlug(city);
    if (!groups.has(slug)) groups.set(slug, []);
    groups.get(slug).push(city);
  }
  const out = new Map();
  for (const [slug, group] of groups) {
    if (group.length === 1) {
      out.set(group[0].id, slug);
      continue;
    }
    for (const city of group) {
      const state = states.find((s) => s.abbr === city.states[0]);
      if (!state) throw new Error(`unknown voivodeship "${city.states[0]}" for city ${city.id}`);
      out.set(city.id, `${slug}-${slugify(state.name)}`);
    }
  }
  const seen = new Map();
  for (const [id, slug] of out) {
    if (seen.has(slug)) throw new Error(`duplicate powiat slug "${slug}" for cities ${seen.get(slug)} and ${id}`);
    seen.set(slug, id);
  }
  return out;
}
