"""Normalization stage — strips email noise before any other stage runs.

Drops quoted reply chains (lines starting with `>`), signature blocks
(everything after a line that is just `--`), and forwarded-message blocks
(everything from a "Forwarded message" marker onward — that content
belongs to whoever originally sent it, not this thread). Slack/platform
content has none of these, so it passes through unchanged.
"""

from __future__ import annotations

from domain.models import AccountContext, ProcessedSignal
from pipeline.base import PipelineStage


class NormalizationStage(PipelineStage):
    def process(
        self, items: list[ProcessedSignal], context: AccountContext
    ) -> list[ProcessedSignal]:
        for item in items:
            item.cleaned_content = self._clean(item.signal.content)
        return items

    @staticmethod
    def _clean(content: str) -> str:
        cleaned_lines: list[str] = []
        for line in content.split("\n"):
            stripped = line.strip()
            if stripped.startswith(">"):
                break  # quoted reply chain — drop it and everything after
            if stripped == "--":
                break  # signature block — drop it and everything after
            if "forwarded message" in stripped.lower():
                break  # forwarded content — drop it and everything after
            cleaned_lines.append(line)
        return "\n".join(cleaned_lines).strip()
