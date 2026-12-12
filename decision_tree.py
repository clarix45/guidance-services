"""Rule-based decision tree used for guidance-request triage.

The guidance office does not treat every request equally: a safety concern must
reach a counselor immediately, a specialist referral needs coordination, and a
routine certificate can wait its turn. Enrolling a request means walking a
decision tree, not guessing a priority in the form.

The tree is intentionally explicit (authored rules, not a trained black box) so
the counselor can audit *why* a request received a priority. Every classification
returns the path it took; that path is stored on the record and shown in the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Triage:
    """Result of walking the triage tree."""

    priority_level: int
    priority_label: str
    lane: str
    path: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "priority_level": self.priority_level,
            "priority_label": self.priority_label,
            "lane": self.lane,
            "path": list(self.path),
        }


class DecisionNode:
    """A node in a decision tree.

    Exactly one of ``branches`` (categorical), ``threshold`` with ``left`` /
    ``right`` (numeric), or ``result`` (leaf) is meaningful.
    """

    def __init__(
        self,
        feature: Optional[str] = None,
        *,
        branches: Optional[Dict[Any, "DecisionNode"]] = None,
        default: Optional["DecisionNode"] = None,
        threshold: Optional[float] = None,
        left: Optional["DecisionNode"] = None,
        right: Optional["DecisionNode"] = None,
        result: Optional[Triage] = None,
        note: str = "",
    ) -> None:
        self.feature = feature
        self.branches = branches
        self.default = default
        self.threshold = threshold
        self.left = left
        self.right = right
        self.result = result
        self.note = note

    @property
    def is_leaf(self) -> bool:
        return self.result is not None

    def walk(self, features: Dict[str, Any], path: List[str]) -> Triage:
        if self.is_leaf:
            return Triage(
                priority_level=self.result.priority_level,
                priority_label=self.result.priority_label,
                lane=self.result.lane,
                path=path + [self.result.priority_label],
            )

        assert self.feature is not None
        value = features.get(self.feature)

        if self.branches is not None:
            label = f"{self.feature}={value}"
            child = self.branches.get(value)
            if child is None:
                child = self.default
            if child is None:
                raise ValueError(f"no branch for {self.feature}={value!r}")
            return child.walk(features, path + [label])

        number = float(value if value is not None else 0)
        comparison = f"{self.feature}<={self.threshold}"
        if number <= float(self.threshold):
            assert self.left is not None
            return self.left.walk(features, path + [comparison])
        assert self.right is not None
        return self.right.walk(features, path + [f"{self.feature}>{self.threshold}"])


class DecisionTree:
    """Wrapper with a friendly ``classify`` entry point and explainability."""

    def __init__(self, root: DecisionNode) -> None:
        self.root = root

    def classify(self, features: Dict[str, Any]) -> Triage:
        return self.root.walk(features, [])

    def explain(self, features: Dict[str, Any]) -> List[str]:
        return self.classify(features).path


def _leaf(priority: int, label: str, lane: str) -> DecisionNode:
    return DecisionNode(result=Triage(priority, label, lane))


#: The guidance office's triage policy, expressed as a tree.
#:
#:   1. Any safety concern is priority 1 and goes straight to a counselor.
#:   2. Specialist referrals are priority 2 (coordination takes lead time).
#:   3. Same/next-day counseling is priority 2; later appointments are routine.
#:   4. Graduation-bound documents within a week are priority 2.
#:   5. Any document due within two days is priority 2.
#:   6. Everything else is routine and joins the FIFO intake lane.
TRIAGE_TREE = DecisionTree(
    DecisionNode(
        "crisis_flag",
        branches={
            True: _leaf(1, "Crisis / immediate safety concern", "counselor_now"),
            False: DecisionNode(
                "service_type",
                branches={
                    "Referral to Specialist": _leaf(2, "Specialist referral", "referral"),
                    "Counseling Appointment": DecisionNode(
                        "days_to_deadline",
                        threshold=1,
                        left=_leaf(2, "Same/next-day counseling", "counselor"),
                        right=_leaf(3, "Scheduled counseling", "counselor"),
                    ),
                    "Good Moral Certificate": DecisionNode(
                        "graduating",
                        branches={
                            True: DecisionNode(
                                "days_to_deadline",
                                threshold=7,
                                left=_leaf(2, "Graduation-bound document", "documents"),
                                right=_leaf(3, "Routine document", "documents"),
                            ),
                            False: DecisionNode(
                                "days_to_deadline",
                                threshold=2,
                                left=_leaf(2, "Document due within two days", "documents"),
                                right=_leaf(3, "Routine document", "documents"),
                            ),
                        },
                    ),
                    "Certificate of Enrollment": DecisionNode(
                        "graduating",
                        branches={
                            True: DecisionNode(
                                "days_to_deadline",
                                threshold=7,
                                left=_leaf(2, "Graduation-bound document", "documents"),
                                right=_leaf(3, "Routine document", "documents"),
                            ),
                            False: DecisionNode(
                                "days_to_deadline",
                                threshold=2,
                                left=_leaf(2, "Document due within two days", "documents"),
                                right=_leaf(3, "Routine document", "documents"),
                            ),
                        },
                    ),
                    "Absence Excuse": DecisionNode(
                        "days_to_deadline",
                        threshold=2,
                        left=_leaf(2, "Document due within two days", "documents"),
                        right=_leaf(3, "Routine document", "documents"),
                    ),
                    "Scholarship Endorsement": DecisionNode(
                        "days_to_deadline",
                        threshold=2,
                        left=_leaf(2, "Document due within two days", "documents"),
                        right=_leaf(3, "Routine document", "documents"),
                    ),
                },
                default=_leaf(3, "Routine guidance request", "intake"),
            ),
        },
    )
)

SERVICE_TYPES = [
    "Counseling Appointment",
    "Referral to Specialist",
    "Good Moral Certificate",
    "Certificate of Enrollment",
    "Absence Excuse",
    "Scholarship Endorsement",
    "Other Guidance Service",
]

PRIORITY_LABELS = {
    1: "Urgent",
    2: "Elevated",
    3: "Routine",
}

LANES = {
    "counselor_now": "Counselor — immediate",
    "referral": "Referral coordination",
    "counselor": "Counseling schedule",
    "documents": "Documents desk",
    "intake": "Intake",
}


def triage_request(
    *,
    service_type: str,
    crisis_flag: bool = False,
    graduating: bool = False,
    days_to_deadline: int = 30,
) -> Triage:
    """Convenience wrapper used by the API and the dataset generator."""
    return TRIAGE_TREE.classify(
        {
            "service_type": service_type,
            "crisis_flag": bool(crisis_flag),
            "graduating": bool(graduating),
            "days_to_deadline": int(days_to_deadline),
        }
    )
