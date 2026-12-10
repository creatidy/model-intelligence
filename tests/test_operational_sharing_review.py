"""Owned research examples, not a receiver, consent checker or redaction proof."""

import hashlib
import unittest
from fractions import Fraction


class OperationalSharingReviewTests(unittest.TestCase):
    def test_owned_mixture_reverses_aggregate_without_proving_quality(self) -> None:
        a = Fraction(4, 5), Fraction(19, 20)
        b = Fraction(7, 10), Fraction(9, 10)
        self.assertTrue(all(x > y for x, y in zip(a, b, strict=True)))
        mixed_a = (9 * a[0] + a[1]) / 10
        mixed_b = (b[0] + 9 * b[1]) / 10
        self.assertEqual(mixed_a, Fraction(163, 200))
        self.assertEqual(mixed_b, Fraction(22, 25))
        self.assertLess(mixed_a, mixed_b)
        self.assertGreater(sum(a) / 2, sum(b) / 2)

    def test_owned_persistent_hash_can_link_a_small_known_dictionary(self) -> None:
        candidates = ("/owned-private/project-a", "/owned-private/project-b", "/owned-private/project-c")
        observed = hashlib.sha256(candidates[1].encode()).hexdigest()
        dictionary = {hashlib.sha256(value.encode()).hexdigest(): value for value in candidates}
        self.assertEqual(dictionary[observed], candidates[1])
        # This controlled attack says nothing about all hashes or actual user data.


if __name__ == "__main__":
    unittest.main()
