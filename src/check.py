"""Evaluate the archived nominal study against independent physical and numerical checks."""

import csv
import json
import numpy as np
from model import ROOT, Field, config, self_image, green_force, flight


def main():
    out = ROOT / "results"

    def read(name):
        with (out / (name + ".csv")).open() as f:
            return list(csv.DictReader(f))

    def col(data, key):
        return np.array([float(row[key]) for row in data])

    checks = []

    def verify(label, value, upper, units):
        passed = bool(np.isfinite(value) and abs(value) <= upper)
        checks.append((label, value, upper, units, "PASS" if passed else "FAIL"))

    c = config()
    summary = json.loads((out / "summary.json").read_text())
    with np.load(out / "field_unit.npz") as d:
        f = Field(d["x_m"], d["y_m"], d["phi_per_volt"])
        verify(
            "field round-trip across both components",
            max(
                np.max(abs(f.e[:, :, j] - d[key]))
                for j, key in enumerate(["ex_per_m", "ey_per_m"])
            ),
            1e-10,
            "1/m",
        )
        verify("odd symmetry of applied potential", abs(f.phi + f.phi[:, ::-1]).max(), 2e-12, "1")
    verify(
        "isolated endpoint from reloaded field", flight(c, f)[1] - summary["baseline"], 2e-10, "m"
    )
    verify(
        "three analytic trajectory comparisons",
        max(col(read("analytic"), "abs_error_m")),
        1e-12,
        "m",
    )
    verify(
        "relative field error versus exact slit",
        float(read("field_exact")[2]["Linf_over_nominal"]),
        1e-4,
        "1",
    )
    mesh = read("mesh")
    errs = col(mesh, "harmonic_Linf")
    verify(
        "observed harmonic order departure from two",
        max(abs(np.log2(errs[:-1] / errs[1:]) - 2)),
        0.03,
        "1",
    )
    verify("fine-grid landing shift", col(mesh, "y_m")[-1] - col(mesh, "y_m")[-2], 1e-8, "m")
    verify("end padding 6 versus 12 mm", np.diff(col(read("domain"), "y_m"))[-1], 1e-8, "m")
    verify("DOP853 tighter tolerance shift", np.diff(col(read("ode"), "y_m"))[-1], 1e-8, "m")
    q = c.charge
    g = c.gap
    y = 0.0003
    actual = green_force(np.array([[0.0, y]]), np.array([q]), g, c.images)[0]
    verify(
        "self image versus one-body Green force",
        abs(actual - np.array([0, self_image(y, q, g, c.images)])).max(),
        1e-20,
        "N",
    )
    verify("midplane self force", self_image(0, q, g, c.images), 1e-21, "N")
    verify("single-plane image limit at d/g=0.01", summary["image_nearwall_ratio"] - 1, 1e-5, "1")
    pos = np.array([[0.003, 0.00002], [0.0032, -0.00006]])
    forces = green_force(pos, np.array([q, -q]), g, c.images)
    verify("total axial internal force", forces[:, 0].sum(), 1e-19, "N")
    for n, terms, label, limit in [
        (8, 12, "halved train step", 1e-8),
        (4, 24, "doubled image cutoff", 1e-9),
    ]:
        rows = [
            r
            for r in read("train_checks")
            if r["pattern"] == "paired"
            and r["mode"] == "slit"
            and int(r["substeps"]) == n
            and int(r["images"]) == terms
        ]
        verify(label, float(rows[0]["max_delta_vs_production_m"]), limit, "m")
    train = read("train")
    alone = col([r for r in train if r["mode"] == "alone"], "delta_m")
    verify("train integrator decoupled versus DOP853", np.max(abs(alone)), 1e-8, "m")
    verify(
        "observed drop overlap",
        max(0.0, 2 * summary["R"] - min(col(read("train_checks"), "min_spacing_m"))),
        0.0,
        "m",
    )
    obs = np.genfromtxt(ROOT / "reference/ikegawa_table1.csv", delimiter=",", names=True)
    predicted = (1.5 * obs["nozzle_m"] ** 2 * obs["measured_spacing_m"]) ** (1 / 3)
    verify(
        "camera check independently reconstructed",
        predicted - summary["published_predicted_D"],
        1e-14,
        "m",
    )
    uq = read("uq_samples")
    yy = col(uq, "y_m")
    verify("Monte Carlo sample count", len(yy) - 2048, 0, "draws")
    verify("ensemble refined-step discrepancy", summary["uq_step_delta"], 1e-8, "m")
    verify(
        "reported quantiles from raw draws",
        np.max(
            abs(
                np.quantile(yy, [0.025, 0.5, 0.975])
                - np.array(
                    [float(read("uq_quantiles")[-1][k]) for k in ["p025_m", "p50_m", "p975_m"]]
                )
            )
        ),
        1e-14,
        "m",
    )
    verify("ensemble mean from raw draws", yy.mean() - summary["uq_mean"], 1e-14, "m")
    with (out / "verification.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "check",
                "observed_difference_or_error",
                "absolute_acceptance_limit",
                "unit",
                "status",
            ]
        )
        w.writerows(checks)
    failed = [label for label, _, _, _, status in checks if status == "FAIL"]
    if failed:
        raise SystemExit("Failed checks: " + ", ".join(failed))
    print(f"{len(checks)} checks passed; results/verification.csv contains values and thresholds.")


if __name__ == "__main__":
    main()
