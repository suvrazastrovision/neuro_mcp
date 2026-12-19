import pytest

from evals.run_eval import accuracy, auroc, best_threshold_accuracy


def test_auroc_perfect_and_inverted():
    assert auroc([3, 4], [1, 2]) == 1.0
    assert auroc([1, 2], [3, 4]) == 0.0


def test_auroc_ties_count_half():
    assert auroc([1, 1], [1, 1]) == 0.5
    assert auroc([2, 1], [1, 0]) == pytest.approx(0.875)


def test_auroc_needs_both_groups():
    with pytest.raises(ValueError):
        auroc([], [1])


def test_accuracy_threshold():
    assert accuracy([50, 30], [20, 45], 40) == 0.5
    assert accuracy([60, 70], [10, 20], 40) == 1.0


def test_best_threshold_accuracy():
    assert best_threshold_accuracy([10, 20], [1, 2]) == 1.0
    assert best_threshold_accuracy([1, 2], [10, 20]) == 0.5  # all-negative cut-off
