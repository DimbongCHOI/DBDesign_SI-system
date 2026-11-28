export const evaluationTypes = ["PM", "고객", "동료", "자기"] as const;
export type EvaluationType = typeof evaluationTypes[number];
export type EvaluationRound = {
  round_id: number;
  year: number;
  half: "상반기" | "하반기";
  confirmed: boolean;
};
export type RoundWeights = {
  round: EvaluationRound;
  weights: { evaluation_type: EvaluationType; weight: number | null }[];
};
export type TypeScore = {
  evaluation_type: EvaluationType;
  average_score: string | null;
  evaluation_count: number;
  scored_evaluation_count: number;
  item_count: number;
  base_weight: number | null;
  applied_weight: number | null;
};
export type ScoreStatus = "scored" | "no_evaluation" | "no_items" | "self_only" | "zero_weight";
export type EmployeeScore = {
  employee_id: string;
  employee_name: string;
  type_scores: TypeScore[];
  effective_weight: number;
  weighted_sum: string | null;
  score: string | null;
  display_score: string | null;
  score_status: ScoreStatus;
};
export type RoundScores = { round: EvaluationRound; scores: EmployeeScore[] };
export type ScoreDetail = {
  round: EvaluationRound;
  employee: EmployeeScore;
  missing_types: EvaluationType[];
  formula: string;
  reason: string | null;
};
