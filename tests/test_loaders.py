"""Loader tests on tiny synthetic fixtures (no real data in the repo)."""

import h5py
import numpy as np
import pandas as pd
import pytest

from forgeguard.data import bosch_cnc, polito, welding_gun


def _write_h5(path, n=4000, seed=0, scale=1.0, sine_hz=None):
    rng = np.random.default_rng(seed)
    x = rng.normal(0, scale, (n, 3)).astype(np.float32)
    if sine_hz is not None:  # a strong tone on X at a known frequency (2 kHz sampling)
        x[:, 0] += 20 * np.sin(2 * np.pi * sine_hz * np.arange(n) / bosch_cnc.FS_HZ)
    x[:, 2] -= 1000  # gravity offset on Z, as in the real files
    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as f:
        f["vibration_data"] = x


def test_bosch_parse_and_features(tmp_path):
    root = tmp_path / "data"
    _write_h5(root / "M01/OP01/good/M01_Aug_2019_OP01_000.h5")
    _write_h5(root / "M01/OP01/bad/M01_Feb_2021_OP01_000.h5", seed=1, scale=3.0)
    df = bosch_cnc.extract_all(root)
    assert list(df["label"]) == ["bad", "good"]          # sorted path order: bad/ before good/
    assert set(df["period"]) == {"Aug_2019", "Feb_2021"}
    assert abs(df["rms_Z"].iloc[1] - 1.0) < 0.1           # gravity offset removed
    assert df["rms_X"].iloc[0] > 2 * df["rms_X"].iloc[1]  # the louder run is the bad one
    bands = [c for c in df.columns if c.startswith("band_") and c.endswith("_X")]
    assert 0.9 < df[bands].iloc[0].sum() <= 1.0 + 1e-9


@pytest.mark.parametrize(("hz", "band"), [(300, "band_200_500_X"), (30, "band_0_50_X"), (700, "band_500_1000_X")])
def test_bosch_band_share_finds_a_known_tone(tmp_path, hz, band):
    # catches a units bug in the band edges (e.g. bins treated as Hz): the tone lands elsewhere
    _write_h5(tmp_path / "M01/OP01/good/M01_Aug_2019_OP01_000.h5", sine_hz=hz)
    row = bosch_cnc.extract_all(tmp_path).iloc[0]
    assert row[band] > 0.9
    assert bosch_cnc.period_order("Feb_2020") < bosch_cnc.period_order("Aug_2020")


def test_bosch_rejects_unknown_name(tmp_path):
    with pytest.raises(ValueError):
        bosch_cnc.parse_name(tmp_path / "random.h5")


def _polito_fixture(tmp_path):
    meta = {"Car Body": [0, 0, 1], "Welding Spot": [0, 1, 0], "Date": ["2023-06-13"] * 3}
    pd.DataFrame({**meta, "Fault": [0, 1, 0]}).to_csv(tmp_path / "labels.csv", index=False)
    for name, pre in (("current", "Current"), ("voltage", "Voltage"), ("force", "Force")):
        vals = np.ones((3, 5)) * (2.0 if name != "force" else 1.0)
        if name == "force":
            vals[2] = 0.0  # one all-zero force curve
        cols = {f"{pre} T-{i}": vals[:, i] for i in range(5)}
        pd.DataFrame({**meta, **cols}).to_csv(tmp_path / f"{name}.csv", index=False)
    return polito.load(tmp_path)


def test_polito_zero_force_is_missing_not_zero(tmp_path):
    feats = polito.curve_features(_polito_fixture(tmp_path))
    assert list(feats["force_missing"]) == [0, 0, 1]
    assert np.isnan(feats.loc[2, "force_mean"]) and feats.loc[0, "force_mean"] == 1.0
    assert feats.loc[2, "current_mean"] == 2.0           # other curves untouched
    # control: metadata columns are not counted as curve samples
    assert polito.zero_force_rows(_polito_fixture(tmp_path)["force"]).tolist() == [False, False, True]


def test_welding_code_normalisation_and_time_to_fault(tmp_path):
    assert welding_gun.normalise_code("E03") == "E003"
    assert welding_gun.normalise_code("e3") == "E003"
    t = pd.date_range("2024-01-01", periods=10, freq="1s")
    df = pd.DataFrame({"x": range(10)}, index=t)
    out = welding_gun.add_time_to_fault(df, pre_fault_hours=3 / 3600)
    assert out["time_to_fault_s"].tolist() == [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]  # counts down to the fault
    assert out["pre_fault"].tolist() == [0] * 6 + [1] * 4                    # last 3 s, inclusive


def _curves(rows):
    """rows: list of (current, voltage, force) arrays of equal length -> loader-shaped dict."""
    n = len(rows[0][0])
    meta = {"Car Body": list(range(len(rows))), "Welding Spot": [0] * len(rows), "Date": ["2023-06-13"] * len(rows)}
    data = {"labels": pd.DataFrame({**meta, "Fault": [0] * len(rows)})}
    for j, (name, pre) in enumerate((("current", "Current T-"), ("voltage", "Voltage T-"), ("force", "Force T-"))):
        cols = {f"{pre}{i}": [r[j][i] for r in rows] for i in range(n)}
        data[name] = pd.DataFrame({**meta, **cols})
    return data


def test_polito_shape_features_on_a_known_trapezoid():
    n = 100
    cur = np.zeros(n)
    cur[20:80] = np.r_[np.linspace(0.05, 1, 10), np.ones(40), np.linspace(1, 0.05, 10)]  # active 20..79
    volt = 2.0 * cur                                       # resistance exactly 2 everywhere
    later = np.roll(cur, 10)                               # same shape, starts 10 samples later
    f = polito.shape_features(_curves([(cur, volt, cur), (later, 2.0 * later, np.zeros(n))]))
    r0 = f.iloc[0]
    assert r0["shape_current_start"] == pytest.approx(0.20)
    assert r0["shape_current_rise"] == pytest.approx(9 / 60)      # ramp: only its last sample (1.0) is >= 0.9
    assert r0["shape_current_plateau"] == pytest.approx(42 / 60)  # 1 + 40 flat + 1
    assert r0["res_mean"] == pytest.approx(2.0) and r0["res_drop"] == pytest.approx(0.0)
    # control: a time shift moves only the start, not the shape
    r1 = f.iloc[1]
    assert r1["shape_current_start"] == pytest.approx(0.30)
    assert r1["shape_current_plateau"] == pytest.approx(r0["shape_current_plateau"])
    assert np.isnan(r1["shape_force_rise"])                       # all-zero force -> missing


def test_polito_shape_ignores_noisy_baseline_and_tiny_current():
    n = 100
    cur = np.full(n, 1e-4)                                  # noisy, non-zero baseline
    cur[20:80] = np.r_[0.002, np.linspace(0.2, 1, 9), np.ones(40), np.linspace(1, 0.2, 10)]
    volt = 2.0 * cur
    volt[20] = 0.5                                          # 0.5 / 0.002 = 250: a near-zero-current spike
    r = polito.shape_features(_curves([(cur, volt, cur)])).iloc[0]
    assert r["shape_current_start"] == pytest.approx(0.21)  # baseline and the 0.002 sample are not "active"
    assert r["res_mean"] == pytest.approx(2.0)              # the spike at tiny current is excluded
