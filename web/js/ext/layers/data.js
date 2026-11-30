import { resourceClass } from "../../icons.js";

export { resourceClass };

const KINDS = new Set(["garrison", "airfield", "landing_site", "wot_unit", "range"]);

export const installationKind = (inst) => (KINDS.has(inst?.kind) ? inst.kind : null);

export function fortTier(inst, military) {
  if (inst.kind === "garrison") return military?.cities?.[inst.city]?.tier === "fortress" ? "major" : "base";
  if (inst.kind === "airfield") return "base";
  return "site";
}

export const isMemorial = (x) => x?.category === "memorial";

export function wonderGlyph(x) {
  if (isMemorial(x)) return "memorial";
  if (x?.category === "national_park") return "natural";
  if (x?.category === "research_university") return "university";
  return "landmark";
}

export function wonderCounts(wonders) {
  const list = wonders?.wonders || [];
  const memorials = list.filter(isMemorial).length;
  return { wonders: list.length - memorials, memorials, markers: wonders?.markers?.length ?? 0 };
}

export function resourceClasses(resources) {
  return new Map((resources?.types || []).map((ty) => [ty.id, resourceClass(ty)]));
}
