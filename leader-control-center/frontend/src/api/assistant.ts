import { DEFAULT_PRIORITY } from "@/lib/priority";
import type { PlanningPriority, StoryDraft } from "@/types/domain";

// The local leader-assistant REST service. In dev, "/assistant" is proxied to
// http://localhost:7860 by vite (see vite.config.ts) to avoid CORS.
const ASSISTANT_URL = import.meta.env.VITE_ASSISTANT_URL ?? "/assistant";

const DRAFT_INSTRUCTIONS =
  "You are drafting a single agile user story for a software initiative. " +
  "Based on the description below, return ONLY a JSON object (no prose, no " +
  "markdown code fences) with exactly these keys:\n" +
  '- "title": string, a concise story title\n' +
  '- "description": string, a short description of the work\n' +
  '- "priority": "P0" (critical), "P1" (high), "P2" (medium), "P3" (low) or "P4" (lowest)\n' +
  '- "acceptanceCriteria": string[], testable acceptance criteria\n\n' +
  "Description:\n";

interface AgentResponse {
  reply: string;
  session_id: string | null;
}

/** Extract the first JSON object from an LLM reply, tolerating code fences. */
function extractJson(text: string): string | null {
  const fenced = text.match(/```(?:json)?\s*([\s\S]*?)```/i);
  const body = fenced ? fenced[1] : text;
  const start = body.indexOf("{");
  const end = body.lastIndexOf("}");
  if (start === -1 || end === -1 || end < start) return null;
  return body.slice(start, end + 1);
}

const PRIORITY_WORDS: Record<string, PlanningPriority> = {
  critical: "P0",
  high: "P1",
  medium: "P2",
  low: "P3",
  lowest: "P4",
};

function coercePriority(value: unknown): PlanningPriority {
  if (typeof value !== "string") return DEFAULT_PRIORITY;
  const text = value.trim();
  if (/^P[0-4]$/i.test(text)) return text.toUpperCase() as PlanningPriority;
  return PRIORITY_WORDS[text.toLowerCase()] ?? DEFAULT_PRIORITY;
}

function parseStoryDraft(reply: string): StoryDraft {
  const json = extractJson(reply);
  let obj: Record<string, unknown> = {};
  if (json) {
    try {
      obj = JSON.parse(json) as Record<string, unknown>;
    } catch {
      /* fall through to defaults / raw reply */
    }
  }

  return {
    title: typeof obj.title === "string" ? obj.title : "",
    // If the agent didn't produce JSON, surface its prose as the description
    // so the user still gets something useful to edit.
    description:
      typeof obj.description === "string"
        ? obj.description
        : json
          ? ""
          : reply.trim(),
    priority: coercePriority(obj.priority),
    acceptanceCriteria: Array.isArray(obj.acceptanceCriteria)
      ? obj.acceptanceCriteria.filter((c): c is string => typeof c === "string")
      : [],
  };
}

/** Draft a story by asking the local leader-assistant agent. */
export async function draftStoryViaAssistant(input: {
  initiativeId: string;
  message: string;
}): Promise<StoryDraft> {
  const res = await fetch(`${ASSISTANT_URL}/api/agent`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: DRAFT_INSTRUCTIONS + input.message }),
  });

  if (!res.ok) {
    throw new Error(`Assistant request failed: ${res.status} ${res.statusText}`);
  }

  const data = (await res.json()) as AgentResponse;
  return parseStoryDraft(data.reply ?? "");
}
