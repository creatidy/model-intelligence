from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from model_intelligence.allowances import Allowance, ApproximateUsage, EstimatedRange, Revision
from model_intelligence.evidence import Observation


class AllowanceHistory(TestCase):
    def test_revision_and_withdrawal_are_not_freshness_or_expiry(self) -> None:
        seen = datetime(2026, 1, 1, tzinfo=UTC)
        day = timedelta(days=1)
        source = Observation(
            "a", "fixture", "official", "documentation", "ref", seen, "unknown", "test", fresh_until=seen + day
        )
        note = Allowance(
            campaign="comparison",
            source=source,
            plan_seat="plan A",
            surface="local",
            model="new",
            speed="Standard",
            billing="included",
            conditions="same plan",
            assertion=ApproximateUsage(Decimal(2), "old"),
        )
        other = replace(
            note, campaign="estimate", assertion=EstimatedRange(2, 5, "messages", "hour"), end=date(2026, 1, 2)
        )
        update = replace(source, observation_id="b", retrieved_at=seen + day, fresh_until=None)
        corrected = replace(note, source=update, end="explicitly indefinite")
        revision = Revision(note, update, seen + 2 * day, corrected)
        self.assertTrue(source.stale(seen + day))
        self.assertEqual(revision.version_at(seen + day), note)
        self.assertIsNone(note.past_end(date(2026, 1, 3)))
        self.assertFalse(other.past_end(date(2026, 1, 2)))
        self.assertTrue(other.past_end(date(2026, 1, 3)))
        self.assertEqual(revision.version_at(seen + 2 * day), corrected)
        self.assertFalse(corrected.past_end(date(2026, 1, 3)))
        withdrawal = Revision(corrected, replace(update, observation_id="c"), seen + 3 * day, None)
        self.assertIsNone(withdrawal.version_at(seen + 3 * day))
        with self.assertRaises(ValueError):
            Revision(note, update, seen + day, replace(other, source=update))
