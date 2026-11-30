from testexplain.classification import confidence_band, rank_analyses
from testexplain.models import FailureAnalysis


def analysis(category="automation bug", severity=3, confidence=0.5):
    return FailureAnalysis(
        test_title="test",
        summary="summary",
        suspected_category=category,
        evidence=["specific supplied fact"] if category != "unknown" else [],
        confidence=confidence,
        severity=severity,
    )


def test_confidence_bands_include_boundaries():
    assert [confidence_band(v) for v in (0, 0.39, 0.4, 0.74, 0.75, 1)] == [
        "low",
        "low",
        "medium",
        "medium",
        "high",
        "high",
    ]


def test_rank_analyses_orders_critical_then_confidence_then_input_order():
    later = analysis(severity=1, confidence=0.7)
    first_equal = analysis(confidence=0.8)
    second_equal = analysis(confidence=0.8)
    earlier = analysis(severity=1, confidence=0.9)
    items = [later, first_equal, second_equal, earlier]
    ranked = rank_analyses(items)
    assert all(
        a is b for a, b in zip(ranked, [earlier, later, first_equal, second_equal])
    )
    assert items[0] is later
    assert ranked is not items


def test_unknown_is_not_promoted_over_supported_analysis():
    unknown = analysis(category="unknown", severity=5, confidence=1)
    supported = analysis(severity=5, confidence=0.1)
    assert rank_analyses([unknown, supported]) == [supported, unknown]


def test_rank_empty_input():
    assert rank_analyses([]) == []
