export type Role = "farmer" | "buyer" | "admin";
export type Lang = "en" | "mr" | "hi";

export interface FarmerProfile {
  state: string;
  district: string;
  village: string;
  farming_experience_years: number | null;
  main_crops: string[];
  onboarding_completed: boolean;
  initial_farm_name: string | null;
  initial_farm_area: number | null;
  initial_farm_area_unit: string | null;
}

export interface BuyerProfile {
  business_name: string;
  contact_person: string;
  business_type: string;
  business_location: string;
  state: string | null;
  district: string | null;
  business_address: string | null;
  gstin: string | null;
  business_registration_number: string | null;
  preferred_commodities: string[];
  verification_status: string;
  verified_at: string | null;
}

export interface User {
  id: number;
  email: string;
  mobile: string;
  mobile_verified: boolean;
  role: Role;
  full_name: string;
  preferred_language: Lang;
  email_verified: boolean;
  notification_preferences: Record<string, boolean>;
  created_at: string;
  farmer_profile: FarmerProfile | null;
  buyer_profile: BuyerProfile | null;
}

export interface Farm {
  id: number;
  name: string;
  state: string;
  district: string;
  village: string;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  area: number;
  area_unit: string;
  ownership_type: string | null;
  lease_end_date: string | null;
  soil_type: string | null;
  irrigation_available: boolean;
  irrigation_sources: string[];
  notes: string | null;
  created_at: string;
  has_boundary: boolean;
  active_crop_cycles: number;
}

export interface StageEvent {
  id: number;
  stage: string;
  observed_on: string;
  notes: string | null;
}

export interface CropCycle {
  id: number;
  farm_id: number;
  farm_name: string | null;
  crop_id: number | null;
  crop_name: string;
  variety_name: string | null;
  season: string | null;
  season_year: number | null;
  area: number;
  area_unit: string;
  status: string;
  growth_stages: string[];
  current_stage: string | null;
  planned_sowing_date: string | null;
  sowing_date: string | null;
  expected_harvest_date: string | null;
  seed_quantity: number | null;
  seed_unit: string | null;
  seed_treatment: string | null;
  planting_method: string | null;
  spacing: string | null;
  irrigation_method: string | null;
  field_preparation: string | null;
  estimated_yield: number | null;
  estimated_yield_unit: string | null;
  expected_price_per_unit: number | null;
  expected_price_unit: string | null;
  harvest_readiness: string | null;
  closed_at: string | null;
  closure_notes: string | null;
  notes: string | null;
  stage_events: StageEvent[];
}

export interface Listing {
  id: number;
  farmer_id: number;
  crop_cycle_id: number;
  commodity: string;
  variety: string | null;
  title: string;
  description: string | null;
  unit: string;
  quantity_total: number;
  quantity_reserved: number;
  quantity_dispatched: number;
  quantity_sold: number;
  quantity_remaining: number;
  min_order_quantity: number | null;
  expected_price: number;
  price_unit: string;
  quality_grade: string | null;
  harvest_date: string | null;
  is_advance_sale: boolean;
  state: string;
  district: string;
  village: string | null;
  image_file_ids: number[];
  status: string;
  published_at: string | null;
  created_at: string;
  farmer_name: string | null;
  is_saved: boolean | null;
}

export interface Offer {
  id: number;
  enquiry_id: number;
  proposed_by_id: number;
  proposer_role: string;
  quantity: number;
  price_per_unit: number;
  price_unit: string;
  delivery_terms: string | null;
  status: string;
  responded_at: string | null;
  parent_offer_id: number | null;
  created_at: string;
}

export interface Enquiry {
  id: number;
  listing_id: number;
  buyer_id: number;
  farmer_id: number;
  quantity_requested: number;
  message: string;
  status: string;
  closed_reason: string | null;
  created_at: string;
  updated_at: string;
  messages: { id: number; sender_id: number; body: string; created_at: string }[];
  offers: Offer[];
  listing_title: string | null;
  listing_unit: string | null;
  commodity: string | null;
  counterparty_name: string | null;
  order_id: number | null;
}

export interface Order {
  id: number;
  listing_id: number;
  enquiry_id: number;
  offer_id: number;
  buyer_id: number;
  farmer_id: number;
  crop_cycle_id: number;
  commodity: string;
  quantity: number;
  unit: string;
  price_per_unit: number;
  price_unit: string;
  total_amount: number;
  status: string;
  delivery_address: string | null;
  expected_delivery_date: string | null;
  payment_status: string;
  cancel_reason: string | null;
  dispute_reason: string | null;
  tracking_note: string | null;
  created_at: string;
  updated_at: string;
  events: { id: number; from_status: string | null; to_status: string; actor_id: number | null; note: string | null; created_at: string }[];
  allowed_actions: string[];
  counterparty: Record<string, any> | null;
}

export interface AgentExecution {
  agent: string;
  status: string;
  inputs_used: Record<string, any>;
  output: Record<string, any>;
  sources: Record<string, any>[];
  missing_information: string[];
  errors: string[];
  limitations: string[];
  started_at: string | null;
  finished_at: string | null;
}

export interface Recommendation {
  priority: "high" | "medium" | "low";
  category: string;
  title: string;
  detail: string;
  evidence: string[];
  basis: string;
}

export interface AnalysisReport {
  id: number;
  report_type: string;
  status: string;
  created_at: string;
  routed_agents: string[];
  duration_ms: number | null;
  report: {
    recommendations: Recommendation[];
    conflicts: { between: string[]; detail: string }[];
    missing_information: string[];
    sources: Record<string, any>[];
    ai_summary: { status: string; text: string | null; message?: string; model?: string };
    farm: Record<string, any> | null;
    crop_cycle: Record<string, any> | null;
    workflow: { engine: string; trace: { node: string; status: string; at: string }[]; checkpoints_recorded: number; duration_ms: number };
    labels: Record<string, string>;
  };
  executions: AgentExecution[];
}

export interface Notification {
  id: number;
  category: string;
  title: string;
  body: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
}
