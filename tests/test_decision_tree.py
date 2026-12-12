#!/usr/bin/env python3
"""Unit tests for the guidance triage decision tree.

Run from the project root:

    python tests/test_decision_tree.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from decision_tree import (  # noqa: E402
    PRIORITY_LABELS,
    SERVICE_TYPES,
    TRIAGE_TREE,
    triage_request,
)


class TriageTreeTests(unittest.TestCase):
    def test_crisis_is_priority_one(self):
        result = triage_request(service_type="Counseling Appointment", crisis_flag=True)
        self.assertEqual(result.priority_level, 1)
        self.assertEqual(result.lane, "counselor_now")

    def test_referral_is_priority_two(self):
        result = triage_request(service_type="Referral to Specialist")
        self.assertEqual(result.priority_level, 2)
        self.assertEqual(result.lane, "referral")

    def test_same_day_counseling_is_priority_two(self):
        result = triage_request(service_type="Counseling Appointment", days_to_deadline=1)
        self.assertEqual(result.priority_level, 2)

    def test_later_counseling_is_routine(self):
        result = triage_request(service_type="Counseling Appointment", days_to_deadline=5)
        self.assertEqual(result.priority_level, 3)

    def test_graduating_student_document_within_week(self):
        result = triage_request(
            service_type="Good Moral Certificate", graduating=True, days_to_deadline=5
        )
        self.assertEqual(result.priority_level, 2)
        self.assertEqual(result.lane, "documents")

    def test_graduating_student_document_far_deadline_is_routine(self):
        result = triage_request(
            service_type="Good Moral Certificate", graduating=True, days_to_deadline=10
        )
        self.assertEqual(result.priority_level, 3)

    def test_document_due_within_two_days_is_elevated(self):
        result = triage_request(
            service_type="Certificate of Enrollment", graduating=False, days_to_deadline=1
        )
        self.assertEqual(result.priority_level, 2)

    def test_document_due_later_is_routine(self):
        result = triage_request(
            service_type="Certificate of Enrollment", graduating=False, days_to_deadline=6
        )
        self.assertEqual(result.priority_level, 3)

    def test_unknown_service_falls_back_to_intake(self):
        result = triage_request(service_type="Something Else")
        self.assertEqual(result.priority_level, 3)
        self.assertEqual(result.lane, "intake")

    def test_path_explains_the_decision(self):
        result = triage_request(
            service_type="Good Moral Certificate", graduating=True, days_to_deadline=3
        )
        self.assertTrue(result.path)
        self.assertIn("service_type=Good Moral Certificate", result.path)
        self.assertIn("Graduation-bound document", result.path)

    def test_every_service_type_is_classified(self):
        for service in SERVICE_TYPES:
            result = triage_request(service_type=service)
            self.assertIn(result.priority_level, (1, 2, 3), service)
            self.assertIn(result.priority_label, list(PRIORITY_LABELS.values()) + [
                "Crisis / immediate safety concern",
                "Specialist referral",
                "Same/next-day counseling",
                "Scheduled counseling",
                "Graduation-bound document",
                "Document due within two days",
                "Routine document",
                "Routine guidance request",
            ])

    def test_priority_never_increases_with_a_later_deadline(self):
        previous = 0
        for days in (0, 1, 2, 5, 7, 8, 30):
            result = triage_request(
                service_type="Good Moral Certificate", graduating=True, days_to_deadline=days
            )
            self.assertGreaterEqual(result.priority_level, previous)
            previous = result.priority_level

    def test_classify_explain_matches_classify(self):
        features = {
            "service_type": "Absence Excuse",
            "crisis_flag": False,
            "graduating": False,
            "days_to_deadline": 1,
        }
        self.assertEqual(TRIAGE_TREE.explain(features), TRIAGE_TREE.classify(features).path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
