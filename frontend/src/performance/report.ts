import { useEffect, useState } from "react";

const stages = ["baseline", "index", "mv"] as const;

type Stage = {
  name: typeof stages[number]; first_ms: number; median_ms: number;
  buffers: number | null; reads: number | null; rows: number; repeats: number;
};
export type Run = {
  created_at: string; oracle_version: string; scope: string; index_used: boolean | null;
  round: { id: number; year: number; half: string };
  shape: { employees: number; rounds: number; evaluations: number; items: number;
    round_evaluations: number; round_items: number };
  index_name: string; mv_name: string; stages: Stage[];
  mv_build_ms: number; mv_refresh_ms: number; mv_allocated_bytes: number | null;
};
type Report = { schema_version: 1; verified: true; runs: Run[] };
type LoadState<T> = { status: "loading" | "empty" | "error" } | { status: "ready"; report: T };

const countFormat = new Intl.NumberFormat("ko-KR");
const timeFormat = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
export const count = (value: number | null) => value === null ? "측정 불가" : countFormat.format(value);
export const milliseconds = (value: number) => timeFormat.format(value) + " ms";

export function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
export const isMetric = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && value >= 0;
export const isOptionalMetric = (value: unknown) => value === null || isMetric(value);

function isRun(value: unknown): value is Run {
  if (!isObject(value) || !isObject(value.round) || !isObject(value.shape) || !Array.isArray(value.stages)) return false;
  const round = value.round;
  const shape = value.shape;
  return typeof value.created_at === "string" && typeof value.oracle_version === "string"
    && typeof value.scope === "string" && typeof value.index_name === "string" && typeof value.mv_name === "string"
    && (value.index_used === null || typeof value.index_used === "boolean")
    && typeof round.id === "number" && typeof round.year === "number" && typeof round.half === "string"
    && ["employees", "rounds", "evaluations", "items", "round_evaluations", "round_items"].every((key) => isMetric(shape[key]))
    && isMetric(value.mv_build_ms) && isMetric(value.mv_refresh_ms) && isOptionalMetric(value.mv_allocated_bytes)
    && value.stages.length === stages.length && value.stages.every((stage, index) =>
      isObject(stage) && stage.name === stages[index] && isMetric(stage.first_ms) && isMetric(stage.median_ms)
        && isOptionalMetric(stage.buffers) && isOptionalMetric(stage.reads)
        && isMetric(stage.rows) && isMetric(stage.repeats) && stage.repeats >= 10);
}

function verifiedReport(value: unknown): value is Report {
  return isObject(value) && value.schema_version === 1 && value.verified === true
    && Array.isArray(value.runs) && value.runs.every(isRun);
}

function emptyReport(report: Report) {
  return report.runs.length === 0;
}

export function usePerformanceReport() {
  return useStaticPerformanceReport("performance-results.json", verifiedReport, emptyReport);
}

const neverEmpty = () => false;

export function useStaticPerformanceReport<T>(
  filename: string,
  validate: (value: unknown) => value is T,
  isEmpty: (report: T) => boolean = neverEmpty,
) {
  const [state, setState] = useState<LoadState<T>>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    async function load() {
      try {
        const response = await fetch(import.meta.env.BASE_URL + filename, {
          signal, cache: "no-cache",
        });
        if (response.status === 404 || (response.ok && response.headers.get("Content-Type")?.includes("text/html"))) {
          if (!signal.aborted) setState({ status: "empty" });
          return;
        }
        if (!response.ok) throw new Error("Report request failed");
        const data: unknown = await response.json();
        if (!validate(data)) throw new Error("Report validation failed");
        if (!signal.aborted) {
          setState(isEmpty(data) ? { status: "empty" } : { status: "ready", report: data });
        }
      } catch {
        if (!signal.aborted) setState({ status: "error" });
      }
    }

    void load();
    return () => controller.abort();
  }, [filename, validate, isEmpty]);

  return state;
}
