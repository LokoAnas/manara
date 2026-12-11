export type Need = {
  id: number; public_code: string; created_at: string; summary_de: string;
  category: string; urgency: "critical" | "high" | "normal" | "low";
  urgency_reason: string | null; person_name: string | null; address: string | null;
  floor: string | null; lat: number | null; lon: number | null;
  lives_alone: number | null; age: number | null; person_lang: string | null;
  status: string; source: string; origin_node: string; duplicate_of: number | null;
};

export type Helper = {
  id: number; public_code: string; name: string; skills: string[]; languages: string[];
  has_car: boolean; status: string; lat: number | null; lon: number | null;
  available_until: string | null; origin_node: string;
};

export type Task = {
  id: number; need_id: number; helper_id: number; score: number; reason: string | null;
  route_order: number | null; status: string; need_code: string; helper_code: string;
  helper_name: string; summary_de: string; address: string | null; floor: string | null;
  urgency: string; need_lat: number | null; need_lon: number | null;
};

export type Rumor = {
  id: number; cluster_id: number; claim_de: string; verdict: string;
  evidence_notice_id: number | null; correction_de: string | null; status: string;
  label_de: string; topic: string; count_60m: number; count_15m: number;
};

export type Radar = {
  minutes: number;
  topics: { topic: string; label_de: string; count: number }[];
  clusters: { cluster_id: number; label_de: string; topic: string; count_60m: number; is_claim: boolean; verdict: string | null; trending: boolean }[];
  sparkline: { bucket_minutes: number; buckets: number; series: Record<string, number[]> };
  spikes: { topic: string; label_de: string; count: number; factor: number }[];
  rumors: Rumor[];
  total_questions: number;
};

export type Power = {
  plugged: boolean; percent: number; mode: "performance" | "saver";
  model_in_use: string; runtime_min_performance: number; runtime_min_saver: number;
  measured_on: string | null; runtime_label: string; source: string;
  override: string | null; simulate: boolean;
};

export type Overview = {
  node: { id: string; name: string; clock: string };
  counts: Record<string, number>;
  needs: Need[];
  helpers: Helper[];
  proposals: Task[];
  tasks: Task[];
  radar: Radar;
  notices: { id: number; number: number; kind: string; text: string; created_at: string }[];
  power: Power;
  ai: { mode: string; model: string; calls: number; fallbacks: number; avg_ms: number };
  map: { bbox: { min_lat: number; max_lat: number; min_lon: number; max_lon: number } | null; streets: string[]; leuchtturm: { lat: number; lon: number } };
  ws: Record<string, number>;
};

export type Variant = {
  lang: string; lang_name: string; dir: "ltr" | "rtl"; text: string | null;
  back_translation_de: string | null; quality: number | null; audio_url: string | null;
  status: string; warn: boolean; ticker: string;
};

export type Announcement = {
  id: number; created_at: string; text_de: string; status: string; variants: Variant[];
};
