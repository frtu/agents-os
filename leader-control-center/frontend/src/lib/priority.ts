import type { PlanningPriority } from "@/types/domain";

// spec 012 FR-2: P0 is the highest.
export const DEFAULT_PRIORITY: PlanningPriority = "P2";
export const PRIORITY_OPTIONS: { value: PlanningPriority; label: string }[] = [
  { value: "P0", label: "P0 · Critical" },
  { value: "P1", label: "P1 · High" },
  { value: "P2", label: "P2 · Medium" },
  { value: "P3", label: "P3 · Low" },
  { value: "P4", label: "P4 · Lowest" },
];
