export interface PromptConfig {
  id: string;
  prompt: string;
  category: string;
  hint: string;
  anchor_word: string;
}

export interface LayerConfig {
  name: string;
  min_km: number;
  max_km: number;
  rule_type: string;
  rule_label: string;
  rule_description: string;
  rule_params: Record<string, unknown>;
  multiplier: number;
  emoji: string;
}

export interface DailyRuleConfig {
  timer_seconds: number;
  burn_up_threshold: number;
  base_lift_km: number;
  max_step_lift_km: number;
  max_altitude_km: number;
  bonus_rules: Record<string, unknown>;
  prompts: PromptConfig[];
  layers: LayerConfig[];
}

export interface DailyConfigResponse {
  day_date: string;
  title: string;
  scoring_version: string;
  config: DailyRuleConfig;
  updated_at: string;
}

export interface StepScoreView {
  step_index: number;
  prompt_id: string;
  prompt_text: string;
  raw_answer: string;
  normalized_answer: string;
  time_taken_ms: number;
  timed_out: boolean;
  is_valid: boolean;
  validation_reason: string;
  predicted_rarity: number;
  chain_similarity: number;
  lift_km: number;
  drag_km: number;
  net_lift_km: number;
  cumulative_altitude_km: number;
  layer_name: string;
  burned_up: boolean;
  reasons: string[];
  scoring_version: string;
  embedding_model?: string;
  rarity_model?: string;
  config_hash?: string;
}

export interface ClimbResultView {
  climb_id: string;
  day_date: string;
  scoring_version: string;
  embedding_model?: string;
  rarity_model?: string;
  config_hash?: string;
  base_altitude_km: number;
  midnight_bonus_km: number;
  total_altitude_km: number;
  layer_reached: string;
  emoji_path: string;
  share_text: string;
  midnight_bonus_revealed: boolean;
  midnight_bonus_breakdown: {
    steps?: Array<{
      step: number;
      answer: string;
      predicted_rarity: number;
      actual_rarity: number;
      bonus_km: number;
    }>;
  };
}

export interface YesterdayBonusView {
  day_date: string;
  base_altitude_km: number;
  midnight_bonus_km: number;
  total_altitude_km: number;
  layer_reached: string;
  breakdown: {
    steps?: Array<{
      step: number;
      answer: string;
      predicted_rarity: number;
      actual_rarity: number;
      bonus_km: number;
    }>;
  };
}

export interface StreakView {
  current_streak: number;
  longest_streak: number;
  last_completed_day: string | null;
}

export interface ClimbStateResponse {
  climb_id: string;
  player_id: string;
  device_id: string;
  handle: string | null;
  day_date: string;
  title: string;
  status: "not_started" | "in_progress" | "completed";
  current_step: number;
  total_steps: number;
  timer_seconds: number;
  seconds_remaining: number;
  scoring_version: string;
  current_altitude_km: number;
  max_altitude_km: number;
  current_layer: LayerConfig;
  layers: LayerConfig[];
  current_prompt: PromptConfig | null;
  steps: StepScoreView[];
  result: ClimbResultView | null;
  yesterday_bonus: YesterdayBonusView | null;
  streak: StreakView;
}

export interface DailyMetricPoint {
  day_date: string;
  daily_players: number;
  completed_climbs: number;
  completion_rate: number;
  avg_altitude_km: number;
  rarity_mae: number | null;
}

export interface MetricsOverviewResponse {
  total_players: number;
  total_climbs: number;
  today_players: number;
  today_completion_rate: number;
  day_3_return_rate: number;
  day_7_return_rate: number;
  overall_rarity_mae: number | null;
  overall_rarity_rmse: number | null;
  daily_series: DailyMetricPoint[];
  top_error_words: Array<{
    day_date: string;
    prompt_id: string;
    answer: string;
    predicted_rarity: number;
    actual_rarity: number;
    actual_count: number;
    total_submissions: number;
    abs_error: number;
  }>;
}
