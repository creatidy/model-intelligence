"""Offline source notes only. Not Terms, an entitlement, or a publication input."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from model_intelligence.evidence import Observation, Quota, instant


@dataclass(frozen=True)
class ApproximateUsage:
    multiple: Decimal
    comparator_model: str  # All other conditions held equal.

    def __post_init__(self) -> None:
        if not self.comparator_model.strip() or not self.multiple.is_finite() or self.multiple <= 0:
            raise ValueError("a positive comparison needs a named model")


@dataclass(frozen=True)
class EstimatedRange:
    low: int
    high: int
    unit: str
    window: str

    def __post_init__(self) -> None:
        if not 0 <= self.low <= self.high or not self.unit.strip() or not self.window.strip():
            raise ValueError("invalid estimate")


@dataclass(frozen=True, kw_only=True)
class Allowance:
    campaign: str
    source: Observation
    plan_seat: str
    surface: str
    model: str
    speed: str | None
    billing: str
    conditions: str
    assertion: Quota | ApproximateUsage | EstimatedRange | Literal["same rate as Standard"]
    # Source calendar days inclusive; no assumed timezone or midnight instant.
    start: date | None = None
    end: date | Literal["unknown", "explicitly indefinite"] = "unknown"

    def __post_init__(self) -> None:
        if isinstance(self.end, date) and self.start and self.end < self.start:
            raise ValueError("end precedes start")
        if isinstance(self.assertion, ApproximateUsage) and self.model == self.assertion.comparator_model:
            raise ValueError("usage comparison requires different models")

    def past_end(self, source_day: date) -> bool | None:
        """False does not establish applicability, freshness or continued availability."""
        if isinstance(self.end, date):
            return source_day > self.end
        return None if self.end == "unknown" else False


@dataclass(frozen=True)
class Revision:
    """One explicit correction or withdrawal, not inferred from a missing page."""

    original: Allowance
    source: Observation
    effective_from: datetime
    replacement: Allowance | None

    def __post_init__(self) -> None:
        _ = instant(self.effective_from)
        if self.replacement and (
            self.replacement.campaign != self.original.campaign or self.replacement.source != self.source
        ):
            raise ValueError("revision must identify the same campaign and cite the new observation")

    def version_at(self, at: datetime) -> Allowance | None:
        """Version boundary only, not a query for active terms."""
        return self.original if instant(at) < instant(self.effective_from) else self.replacement


def examples() -> tuple[Allowance, ...]:
    """OpenAI Help, observed to minute precision. No stable publisher version supplied."""
    observed = datetime(2026, 12, 12, 23, 48, tzinfo=UTC)

    def help_page(article: str) -> Observation:
        return Observation(
            f"{article}@{observed.isoformat()}",
            "OpenAI Help Center",
            "official",
            "documentation",
            f"https://help.openai.com/en/articles/{article}",
            observed,
            "unknown",
            "factual citation only; no redistribution rights assumed",
            observed_at=observed,
        )

    work = help_page("20001275-chatgpt-work-and-codex")
    business = help_page("12003714-chatgpt-business-models-and-limits")
    return (
        Allowance(
            campaign="astra-included",
            source=work,
            plan_seat="Plus, Pro or Business seats with included Work and Codex usage",
            surface="Work and Codex",
            model="GPT-6.3 Astra",
            speed="Standard",
            billing="included usage only; not purchased credits or API",
            conditions="Same eligible plan and seat; rollout and permissions apply. Task-dependent; window unknown.",
            assertion=ApproximateUsage(Decimal(3), "GPT-6.2 Astra"),
        ),
        *(
            Allowance(
                campaign=f"local-estimate-{model}",
                source=business,
                plan_seat="Business Standard",
                surface="Work and Codex",
                model=model,
                speed=None,
                billing="included usage",
                conditions="Shared with cloud chats; depends on task and access; weekly limits may apply.",
                assertion=EstimatedRange(low, high, "local messages", "5 hours"),
            )
            for model, low, high in (("GPT-6.3 Astra", 18, 150), ("GPT-6.2 Astra", 6, 50))
        ),
        Allowance(
            campaign="business-fast",
            source=business,
            plan_seat="Business Standard or Premium",
            surface="Work and Codex",
            model="supported models only",
            speed="Fast",
            billing="included allowance or workspace credits",
            conditions="Where supported; usual Fast rates afterward. No combined multiplier asserted.",
            assertion="same rate as Standard",
            end=date(2026, 12, 31),
        ),
        Allowance(
            campaign="shared-chat-pro",
            source=business,
            plan_seat="Business Standard",
            surface="Chat",
            model="GPT-6 Pro and GPT-5.6 Sol Pro",
            speed=None,
            billing="included usage",
            conditions="Shared across both models, separate from Work and Codex.",
            assertion=Quota(Decimal(15), "Pro messages", "month"),
        ),
    )


if __name__ == "__main__":
    from pprint import pprint

    pprint(examples())
