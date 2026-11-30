import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { CropCycle, Farm } from "./types";

export function useFarms() {
  return useQuery({ queryKey: ["farms"], queryFn: async () => (await api.get<Farm[]>("/farms")).data });
}

export function useCycles(params?: { farm_id?: number; status?: string }) {
  return useQuery({
    queryKey: ["crop-cycles", params ?? {}],
    queryFn: async () => (await api.get<CropCycle[]>("/crop-cycles", { params })).data,
  });
}

export const OPEN_CYCLE_STATUSES = "planned,active,harvested";

export const AREA_UNITS = [
  { value: "acre", label: "Acre" },
  { value: "hectare", label: "Hectare" },
  { value: "guntha", label: "Guntha" },
];
export const MASS_UNITS = [
  { value: "kg", label: "kg" },
  { value: "quintal", label: "Quintal" },
  { value: "tonne", label: "Tonne" },
];
export const SEASONS = [
  { value: "kharif", label: "Kharif" },
  { value: "rabi", label: "Rabi" },
  { value: "zaid", label: "Zaid" },
  { value: "perennial", label: "Perennial" },
  { value: "other", label: "Other" },
];
export const EXPENSE_CATEGORIES = ["seed", "fertilizer", "pesticide", "labour", "irrigation", "machinery", "transport", "storage", "land_lease", "packaging", "other"].map(
  (v) => ({ value: v, label: v.replace("_", " ").replace(/\b\w/g, (c) => c.toUpperCase()) }),
);
export const ACTIVITY_TYPES = [
  "irrigation", "fertilizer", "inspection", "pest_monitoring", "spraying", "harvest_preparation", "equipment_maintenance", "sowing", "land_preparation", "other",
].map((v) => ({ value: v, label: v.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) }));
export const INPUT_CATEGORIES = ["seed", "fertilizer", "organic_manure", "pesticide", "herbicide", "irrigation_material", "equipment", "other"].map((v) => ({
  value: v,
  label: v.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
}));
export const SEVERITIES = ["none", "low", "moderate", "high", "severe"].map((v) => ({ value: v, label: v[0].toUpperCase() + v.slice(1) }));
export const OBSERVATION_TYPES = [
  { value: "general", label: "General" },
  { value: "pest", label: "Pest sighting" },
  { value: "disease", label: "Disease symptoms" },
  { value: "nutrient", label: "Nutrient deficiency" },
  { value: "weather_damage", label: "Weather damage" },
];
