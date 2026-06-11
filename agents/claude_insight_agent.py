"""Claude-backed InsightAgent.

Implements only the narrative half (`_generate_narrative`) — deterministic
facts come from the base class via `SnapshotFacts`. Sends the bounded
prompt from `prompt_builder` to the Claude API and forces a tool call
(`submit_snapshot_narrative`) so the model's output is structured JSON
matching `SnapshotNarrative`.

A `GPTInsightAgent` / `GeminiInsightAgent` would follow the same shape:
same prompt, same narrative schema, different SDK client.
"""

from __future__ import annotations

import anthropic

from agents.base import InsightAgent
from agents.narrative import SnapshotNarrative
from agents.prompt_builder import build_prompt
from agents.snapshot_facts import SnapshotFacts
from domain.models import AccountContext, ProcessedSignal, Risk, WeeklySnapshot

DEFAULT_MODEL = "claude-sonnet-4-5"

NARRATIVE_TOOL = {
    "name": "submit_snapshot_narrative",
    "description": "Submit the narrative portion of the weekly account health snapshot.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "1-3 sentence executive summary of the account's status.",
            },
            "key_signals": {
                "type": "array",
                "items": {"type": "string"},
                "description": 'References to this week\'s signals, formatted "[<signal_id>] <note>".',
            },
            "opportunities": {
                "type": "array",
                "items": {"type": "string"},
            },
            "additional_risks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "evidence": {"type": "string"},
                    },
                    "required": ["description", "evidence"],
                },
                "description": "New risks not already covered by the carried-forward risks.",
            },
            "additional_changes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Notable changes beyond the resolved-item/status changes already determined.",
            },
            "additional_recommended_actions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Follow-ups beyond the standing actions already determined.",
            },
        },
        "required": [
            "summary",
            "key_signals",
            "opportunities",
            "additional_risks",
            "additional_changes",
            "additional_recommended_actions",
        ],
    },
}


class ClaudeInsightAgent(InsightAgent):
    def __init__(self, client: anthropic.Anthropic | None = None, model: str = DEFAULT_MODEL):
        self.client = client or anthropic.Anthropic()
        self.model = model

    def _generate_narrative(
        self,
        context: AccountContext,
        processed_signals: list[ProcessedSignal],
        previous_snapshot: WeeklySnapshot | None,
        facts: SnapshotFacts,
        week_of: str,
    ) -> SnapshotNarrative:
        prompt = build_prompt(context, processed_signals, previous_snapshot, facts, week_of)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            tools=[NARRATIVE_TOOL],
            tool_choice={"type": "tool", "name": "submit_snapshot_narrative"},
            messages=[{"role": "user", "content": prompt}],
        )

        tool_use = next(block for block in response.content if block.type == "tool_use")
        data = tool_use.input

        return SnapshotNarrative(
            summary=data["summary"],
            key_signals=data["key_signals"],
            opportunities=data["opportunities"],
            additional_risks=[Risk(**r) for r in data["additional_risks"]],
            additional_changes=data["additional_changes"],
            additional_recommended_actions=data["additional_recommended_actions"],
        )
