import numpy as np
import pytest

from forgeguard.detect.residuals import (
    LagModel,
    attribution_features,
    rule_attribution,
    unreported_writes,
)
from forgeguard.detect.threshold import alarm_cases, cases_per_day, threshold_for_budget
from forgeguard.eval.metrics import event_metrics, label_events, mean_ci95
from forgeguard.eval.splits import assert_no_leak, group_kfold, group_split
from forgeguard.triage.triage import CANNOT_TELL, CostRule
from forgeguard_lab.injector import inject_attack, inject_fault, simulate_machine


def test_alarm_cases_merge():
    t = np.arange(10, dtype=float) * 30
    a = np.array([1, 1, 0, 0, 0, 1, 0, 0, 0, 0], bool)
    assert alarm_cases(a, t, merge_gap_s=60) == [(0, 1), (5, 5)]


def test_threshold_meets_budget():
    rng = np.random.default_rng(0)
    t = np.arange(3 * 86400, dtype=float)
    s = rng.normal(size=t.size)
    th = threshold_for_budget(s, t, budget_per_day=1, merge_gap_s=60)
    assert cases_per_day(s > th, t, 60) <= 1


def test_group_split_no_leak_and_control():
    g = np.repeat(["E01", "E02", "E03", "E04"], 5)
    for tr, te in group_kfold(g, k=2):
        assert_no_leak(g, tr, te)
    with pytest.raises(ValueError):  # failure control: a leaking split must be caught
        assert_no_leak(g, np.arange(0, 12), np.arange(8, 20))
    tr, te = group_split(g, ["E04"])
    assert set(g[te]) == {"E04"}


def test_cost_rule_bands():
    r3 = CostRule(cost_ratio=50, review_cost=0.3)
    assert r3.decide(0.9) == "attack"
    assert r3.decide(0.001) == "fault"
    assert r3.decide(0.3) == CANNOT_TELL


def test_events_and_ci():
    assert label_events(np.array([0, 1, 1, 0, 1])) == [(1, 2), (4, 4)]
    m = mean_ci95([1.0, 1.0, 1.0])
    assert m["mean"] == 1.0 and m["ci95"] == 0.0


def _sim(seed=0):
    rng = np.random.default_rng(seed)
    t, s, m, changes = simulate_machine(6000, rng=rng)
    model = LagModel.fit(s[:3000], m[:3000])
    return rng, t, s, m, model


def test_lag_model_recovers_plant():
    *_, model = _sim()
    assert 0.85 < model.a < 0.93 and 0.9 < model.gain < 1.1


def test_command_vs_physics_separates_insider_attack_from_drift():
    rng, t, s, m, model = _sim()
    changes = [i for i in range(600, 6000, 600)]     # approved recipe schedule
    rng_n = (s[:3000].min(), s[:3000].max())
    atk = inject_attack(s, m, model, "insider", 4321, 300, rng)
    flt = inject_fault(s, m, model, "drift", 4321, 900, rng)
    kw = dict(min_step=0.1, approved_idx=changes, normal_range=rng_n)

    fa = attribution_features(model, atk.setpoint_reported, atk.measured_reported, t, **kw)
    ff = attribution_features(model, flt.setpoint_reported, flt.measured_reported, t, **kw)
    va = rule_attribution(fa, z_alarm=4)
    vf = rule_attribution(ff, z_alarm=4)
    # Attack: the off-schedule write is flagged at once and physics stays consistent.
    assert (va[4321:4400] == "attack").all()
    assert "fault" not in set(va[4321:4621])
    # Drift: physics leaves the command with no write -> fault, never attack.
    assert "fault" in set(vf[4321:5221]) and "attack" not in set(vf)
    # Failure control: the same attack with the write marked as approved is not "attack".
    fa_ok = attribution_features(model, atk.setpoint_reported, atk.measured_reported, t,
                                 min_step=0.1, approved_idx=changes + [4321], normal_range=(0, 99))
    assert "attack" not in set(rule_attribution(fa_ok, z_alarm=4)[4321:4400])


def test_stealthy_attack_hides_the_command_but_not_from_the_network_tap():
    rng, t, s, m, model = _sim(1)
    st = inject_attack(s, m, model, "stealthy", 4321, 900, rng)
    f = attribution_features(model, st.setpoint_reported, st.measured_reported, t, min_step=0.1,
                             approved_idx=list(range(600, 6000, 600)))
    assert f["cmd_recent"].iloc[4500:5000].sum() == 0          # sensors show no command
    v = rule_attribution(f, z_alarm=4)[4321:5221]
    assert "attack" not in set(v)                               # looks like a fault...
    idx = [w["t_idx"] for w in st.network_writes]
    assert len(unreported_writes(idx, st.setpoint_reported, 0.0001)) == len(idx)  # ...tap sees it


def test_event_metrics_counts_false_cases():
    t = np.arange(1000, dtype=float)
    y = np.zeros(1000, int)
    y[500:520] = 1
    sc = np.zeros(1000)
    sc[505] = 5
    sc[100] = 5
    em = event_metrics(sc, y, t, threshold=1)
    assert em["events_detected"] == 1 and em["false_cases"] == 1 and em["median_delay_s"] == 5
