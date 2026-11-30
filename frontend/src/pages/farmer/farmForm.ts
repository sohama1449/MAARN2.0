import type { FieldDef } from "../../components/RecordManager";
import { AREA_UNITS } from "../../lib/hooks";

export const FARM_FIELDS: FieldDef[] = [
  { name: "name", label: "Farm name", required: true },
  { name: "state", label: "State", required: true },
  { name: "district", label: "District", required: true },
  { name: "village", label: "Village / town", required: true },
  { name: "area", label: "Area", type: "number", required: true, min: 0.0001 },
  { name: "area_unit", label: "Area unit", type: "select", required: true, options: AREA_UNITS, defaultValue: "acre" },
  { name: "latitude", label: "Latitude", type: "number", min: -90, max: 90, hint: "Needed for weather. Use 'Use my location' while at the farm." },
  { name: "longitude", label: "Longitude", type: "number", min: -180, max: 180 },
  {
    name: "ownership_type", label: "Ownership", type: "select",
    options: [{ value: "owned", label: "Owned" }, { value: "leased", label: "Leased" }, { value: "shared", label: "Shared" }, { value: "other", label: "Other" }],
  },
  { name: "lease_end_date", label: "Lease end date", type: "date" },
  { name: "soil_type", label: "Soil type", hint: "e.g. black, red, alluvial, laterite" },
  { name: "irrigation_available", label: "Irrigation available", type: "checkbox" },
  { name: "address", label: "Address / landmark", type: "textarea" },
  { name: "notes", label: "Notes", type: "textarea" },
];
