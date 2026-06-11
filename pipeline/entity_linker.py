"""Entity linking stage — ties each signal back to the parts of
AccountContext it's about.

This is what lets the Insight Agent (and the Thread later) say "this
update relates to OI-2" or "this affects the mobile_workforce module"
instead of just handing over raw text. Links come from three sources:

- module names mentioned in the text (or in platform telemetry metadata)
- open items whose description shares enough vocabulary with the text
- stakeholders mentioned by name, or present as a participant's email
"""

from __future__ import annotations

from domain.models import AccountContext, ProcessedSignal
from pipeline.base import PipelineStage
from pipeline.text_utils import tokenize

MIN_OPEN_ITEM_OVERLAP = 2


class EntityLinkingStage(PipelineStage):
    def process(
        self, items: list[ProcessedSignal], context: AccountContext
    ) -> list[ProcessedSignal]:
        for item in items:
            tokens = tokenize(item.cleaned_content)
            linked: dict[str, list[str]] = {
                "modules": self._linked_modules(item, tokens, context),
                "open_items": self._linked_open_items(tokens, context),
                "stakeholders": self._linked_stakeholders(item, tokens, context),
            }
            item.linked_entities = {k: v for k, v in linked.items() if v}

        return items

    @staticmethod
    def _linked_modules(
        item: ProcessedSignal, tokens: set[str], context: AccountContext
    ) -> list[str]:
        linked = []
        for module in context.modules_licensed:
            module_tokens = tokenize(module.replace("_", " "))
            if module_tokens and module_tokens.issubset(tokens):
                linked.append(module)

        module_meta = item.signal.metadata.get("module")
        if module_meta and module_meta not in linked:
            linked.append(module_meta)

        return linked

    @staticmethod
    def _linked_open_items(tokens: set[str], context: AccountContext) -> list[str]:
        linked = []
        for open_item in context.open_items:
            description_tokens = tokenize(open_item.description)
            if len(tokens & description_tokens) >= MIN_OPEN_ITEM_OVERLAP:
                linked.append(open_item.id)
        return linked

    @staticmethod
    def _linked_stakeholders(
        item: ProcessedSignal, tokens: set[str], context: AccountContext
    ) -> list[str]:
        linked = []
        participant_emails = {p.lower() for p in item.signal.participants}
        user_meta = (item.signal.metadata.get("user") or "").lower()

        for stakeholder in context.stakeholders:
            email = (stakeholder.email or "").lower()
            mentioned_by_name = tokenize(stakeholder.name).issubset(tokens) and bool(stakeholder.name)
            if email and (email in participant_emails or email == user_meta):
                linked.append(stakeholder.name)
            elif mentioned_by_name:
                linked.append(stakeholder.name)

        return linked
