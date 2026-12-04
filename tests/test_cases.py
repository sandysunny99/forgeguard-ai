"""Cases across watch windows: one incident stays one case, and an attack is not overturned."""

import pytest

from forgeguard.cases.builder import Case, CaseTracker, Evidence, correlate, merge_into


def _case(machine, start, end, p_attack, note):
    return Case(machine, "R2", start, end, score=start / 100, p_attack=p_attack,
                evidence=[Evidence("command" if p_attack > 0.5 else "residual", note)])


def test_tracker_merges_the_next_window_into_one_case():
    tr = CaseTracker(gap_s=60)
    first, new1 = tr.add(_case("gun_E01", 100, 130, 0.9, "setpoint 4.0 -> 4.6"))
    merged, new2 = tr.add(_case("gun_E01", 135, 165, 0.05, "residual while settling"))
    assert new1 and not new2 and merged is first
    assert merged.case_id == "gun_E01-100" and merged.end_s == 165
    assert merged.p_attack == 0.9                        # the settling window does not overturn the attack
    assert len(merged.evidence) == 2


def test_tracker_opens_a_new_case_after_the_gap_and_per_machine():
    tr = CaseTracker(gap_s=60)
    tr.add(_case("gun_E01", 100, 130, 0.9, "a"))
    _, new_other = tr.add(_case("gun_E02", 131, 160, 0.9, "b"))
    _, new_late = tr.add(_case("gun_E01", 191, 220, 0.05, "c"))   # 61 s after 130: control, must not merge
    assert new_other and new_late
    assert [c.case_id for c in tr.expire(now_s=270)] == ["gun_E02-131"]   # idle 110 s > 60; E01 only 50 s
    assert list(tr.open) == ["gun_E01"]


def test_merge_refuses_other_machines_and_dedups_evidence():
    a, b = _case("gun_E01", 0, 10, 0.2, "same"), _case("gun_E01", 20, 30, 0.1, "same")
    assert len(merge_into(a, b).evidence) == 1
    with pytest.raises(ValueError):
        merge_into(a, _case("gun_E02", 40, 50, 0.1, "x"))


def test_correlate_uses_the_same_merge():
    cs = correlate([_case("gun_E01", 0, 10, 0.9, "w"), _case("gun_E01", 30, 40, 0.1, "r")], window_s=60)
    assert len(cs) == 1 and cs[0].p_attack == 0.9
