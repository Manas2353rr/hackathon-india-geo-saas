// ============================================================================
// API Types - Matching backend Pydantic models
// ============================================================================

export type RBIZoneType = 'rural' | 'semi-urban' | 'urban' | 'metro';

// --- Address Validation ---

export interface AddressRequest {
  village: string;
  pincode?: string;
  district?: string;
  subdistrict?: string;
  state: string;
  fuzzy_threshold?: number;
  max_alternatives?: number;
}

export interface VillageMatch {
  village_code: string;
  area_name: string;
  confidence: number;
  state_code: string;
  state_name: string;
  district_code: string;
  district_name: string;
  subdistrict_code: string;
  subdistrict_name: string;
  pincode?: string;
  latitude?: number;
  longitude?: number;
}

export interface ValidationResult {
  is_valid: boolean;
  confidence: number;
  matched_village?: VillageMatch;
  alternative_matches: VillageMatch[];
  rbi_zone?: RBIZoneType;
  validation_errors: string[];
}

export interface AddressResponse {
  success: boolean;
  result?: ValidationResult;
  processing_time_ms: number;
  trace_id?: string;
}

// --- Financial Inclusion ---

export interface ScoringRequest {
  district: string;
  state: string;
  include_pmjdy?: boolean;
  include_unbanked_zones?: boolean;
  unbanked_threshold?: number;
}

export interface InclusionScore {
  district: string;
  state: string;
  score: number;
  pmjdy_coverage: number;
  branch_density: number;
  atm_density: number;
  unbanked_population_estimate: number;
  priority_sector_flags: string[];
  recommended_for_expansion: boolean;
}

export interface UnbankedZone {
  district: string;
  state: string;
  subdistrict?: string;
  rbi_zone: RBIZoneType;
  inclusion_score: number;
  population_estimate: number;
  nearest_branch_distance_km: number;
  village_count: number;
  priority_level: string;
}

export interface DistrictRanking {
  rank: number;
  district: string;
  state: string;
  inclusion_score: number;
  village_count: number;
  unbanked_villages: number;
  expansion_potential: string;
  rbi_zone: RBIZoneType;
}

export interface ScoringResponse {
  success: boolean;
  inclusion_score?: InclusionScore;
  unbanked_zones?: UnbankedZone[];
  district_rankings?: DistrictRanking[];
  processing_time_ms: number;
  trace_id?: string;
}

// --- Orchestrator / NL Query ---

export interface QueryRequest {
  query: string;
  session_id?: string;
  context?: Record<string, unknown>;
}

export interface OrchestratorResponse {
  answer: string;
  agents_invoked: string[];
  kyc_results?: ValidationResult[];
  financial_scores?: InclusionScore[];
  session_id: string;
  trace_id: string;
}

// --- Health ---

export interface HealthResponse {
  status: string;
  database_connected: boolean;
  agents_available: boolean;
  timestamp: string;
  version: string;
}

// --- Error ---

export interface ErrorResponse {
  error: string;
  message: string;
  detail?: string;
  status_code: number;
}
