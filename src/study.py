"""Run the full deterministic experiment; tables use SI unless dimensionless."""

import csv
import json
import platform
import numpy as np
import scipy
from scipy.special import iv
from scipy.stats import spearmanr
from model import (
    ROOT,
    EPS,
    COULOMB,
    config,
    radius,
    mass,
    Field,
    dirichlet,
    flight,
    ensemble,
    train,
    self_image,
)

OUT = ROOT / "results"


def table(name, columns, rows):
    with (OUT / (name + ".csv")).open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns.split(","))
        w.writerows(rows)


def main():
    OUT.mkdir(exist_ok=True)
    c = config()
    field = Field.solve(c, c.field_step)
    np.savez_compressed(
        OUT / "field_unit.npz",
        x_m=field.x,
        y_m=field.y,
        phi_per_volt=field.phi,
        ex_per_m=field.e[..., 0],
        ey_per_m=field.e[..., 1],
    )
    r = radius(c.nozzle, c.jet_speed, c.frequency)
    m = mass(r, c.density)
    q = c.charge
    u = c.jet_speed
    g = c.gap
    v = c.voltage
    qR = 8 * np.pi * np.sqrt(EPS * c.tension * r**3)
    a = c.nozzle / 2
    Re = 2 * r * c.gas_density * u / c.gas_viscosity
    s = {
        "R": r,
        "m": m,
        "q_m": q / m,
        "qR": qR,
        "fissility": (q / qR) ** 2,
        "tau_e": EPS * c.epsilon_r / c.conductivity,
        "tau_c": np.sqrt(c.density * r**3 / c.tension),
        "Re": Re,
        "Oh_j": c.viscosity / np.sqrt(c.density * c.tension * a),
        "We_g": c.gas_density * u**2 * 2 * r / c.tension,
        "Ca_E": EPS * (v / g) ** 2 * r / c.tension,
        "spacing": u / c.frequency,
        "pressure": c.density * (u / c.discharge_coefficient) ** 2 / 2,
        "Ceff": q / c.charging_voltage,
        "spacing_diam": u / c.frequency / (2 * r),
        "Cd_SN": 24 / Re * (1 + 0.15 * Re**0.687),
        "Cd_BP": 24 / Re * (1 + 0.189 * Re**0.632),
    }
    modes = [
        ("box_inviscid", "box", "none", False),
        ("FD_inviscid", "FD", "none", False),
        ("box_SN", "box", "SN", False),
        ("FD_stokes", "FD", "stokes", False),
        ("FD_SN", "FD", "SN", False),
        ("FD_SN_image", "FD", "SN", True),
    ]
    rows = []
    traces = []
    for name, profile, law, images in modes:
        z = flight(c, field, profile=profile, law=law, images=images, trace=True)
        rows.append([name, *z[-1, 1:]])
        traces.extend([[name, *line] for line in z])
    table("ablation", "case,t_s,y_m,ux_m_s,uy_m_s", rows)
    table("traces", "case,x_m,t_s,y_m,ux_m_s,uy_m_s", traces)
    base = rows[-1][2]
    s["baseline"] = base
    sweeps = []
    elastic = []
    for param, kw, nom, factors in [
        ("q_m", "q", q, [0, 0.5, 0.75, 1, 1.25, 1.5]),
        ("U", "u", u, [0.8, 0.9, 1, 1.1, 1.2]),
        ("V", "v", v, [0, 0.25, 0.5, 0.75, 1, 1.25, 1.5]),
    ]:
        for f in factors:
            val = nom * f
            z = flight(c, field, **{kw: val})
            sweeps.append((param, f, val / m if kw == "q" else val, z[1], z[0]))
        dy = flight(c, field, **{kw: nom * 1.01})[1] - flight(c, field, **{kw: nom * 0.99})[1]
        elastic.append((param, dy / (0.02 * base)))
    table("sweep", "parameter,factor,input_SI,y_m,t_s", sweeps)
    table("elasticity", "parameter,log_slope", elastic)
    mesh = []
    analytic = []
    for h in [0.0001, 0.00005, 0.000025, 0.0000125]:
        f = Field.solve(c, h)
        x = f.x
        y = f.y
        k = np.pi / c.gap
        # Analytic harmonic function on a square, non-zero boundary on one face.
        xx = np.linspace(0, g, round(g / h) + 1)
        yy = xx.copy()
        ref = np.sin(k * xx[:, None]) * np.sinh(k * yy[None, :]) / np.sinh(k * g)
        b = ref.copy()
        b[1:-1, 1:-1] = 0
        err = np.max(abs(dirichlet(xx, yy, b) - ref))
        lap = (f.phi[2:, 1:-1] + f.phi[:-2, 1:-1] - 2 * f.phi[1:-1, 1:-1]) / f.dx**2 + (
            f.phi[1:-1, 2:] + f.phi[1:-1, :-2] - 2 * f.phi[1:-1, 1:-1]
        ) / f.dy**2
        mesh.append(
            (
                h,
                len(x),
                len(y),
                err,
                abs(lap).max() * h**2,
                flight(c, f)[1],
                v * f.at((c.start + c.end) / 2, 0.0)[1],
                v * f.at(c.start / 2, 0.0)[1],
            )
        )
    table("mesh", "h_m,nx,ny,harmonic_Linf,scaled_residual,y_m,Ecenter_V_m,Eupstream_V_m", mesh)
    for name, beta in [("none", 0.0), ("stokes", 9 * c.gas_viscosity / (2 * c.density * r**2))]:
        T = lambda x: -np.log1p(-beta * x / u) / beta if beta else x / u
        H = lambda t: (t + np.expm1(-beta * t) / beta) / beta if beta else 0.5 * t * t
        t = T(c.target)
        y = q * v / (g * m) * (H(t - T(c.start)) - H(t - T(c.end))) - c.gravity * H(t)
        z = flight(c, field, profile="box", law=name, images=False)
        analytic.append((name, y, z[1], abs(y - z[1])))
    neutral = flight(c, field, q=0, law="none", images=False)[1]
    exact = -0.5 * c.gravity * (c.target / u) ** 2
    analytic.append(("neutral_ballistic", exact, neutral, abs(exact - neutral)))
    table("analytic", "case,exact_m,computed_m,abs_error_m", analytic)
    # Continuum midplane Green transfer, including the specified ramp.
    xcheck = np.linspace(0, c.target, 601)

    def smooth_tanh(x):
        w = c.transition
        return (
            g
            / (2 * np.pi * w)
            * (np.log(np.cosh(np.pi * (x + w / 2) / g)) - np.log(np.cosh(np.pi * (x - w / 2) / g)))
        )

    ideal = (v / g) * (smooth_tanh(xcheck - c.start) - smooth_tanh(xcheck - c.end))
    fieldcheck = []
    for h in [100e-6, 50e-6, 25e-6, 12.5e-6]:
        test = Field.solve(c, h)
        error = v * test.at(xcheck, 0)[:, 1] - ideal
        fieldcheck.append(
            (h, np.max(abs(error)), np.sqrt(np.mean(error**2)), np.max(abs(error)) / (v / g))
        )
    table("field_exact", "h_m,Linf_V_m,rms_V_m,Linf_over_nominal", fieldcheck)
    table(
        "coflow",
        "gas_u_m_s,t_s,y_m,ux_m_s,uy_m_s",
        [(gas, *flight(c, field, gas_u=gas)) for gas in [0.0, 4.5, 9.0]],
    )
    pad = [
        (p, flight(c, Field.solve(c, c.field_step, padding=p))[1]) for p in [0.003, 0.006, 0.012]
    ]
    table("domain", "padding_m,y_m", pad)
    ode = [(tol, flight(c, field, rtol=tol)[1]) for tol in [2e-7, 2e-9, 2e-11]]
    table("ode", "rtol,y_m", ode)
    # Code interaction relative to an independently propagated drop of the same charge.
    isolated = {1: base, 0: flight(c, field, q=0)[1]}
    rows = []
    traincheck = []
    train_data = {}
    for name, pat in [("ones", [1]), ("paired", [1, 1, 0, 0])]:
        for mode in ["slit", "free", "alone"] if name == "paired" else ["slit"]:
            arr, sep = train(c, field, 25, pat, mode=mode)
            train_data[(name, mode)] = arr
            for i, (t, y) in enumerate(arr):
                ch = pat[i % len(pat)]
                rows.append((name, mode, i, ch * q, t, t - i / c.frequency, y, y - isolated[ch]))
            traincheck.append((name, mode, 25, 4, c.images, sep, 0.0))
    ref = train_data["paired", "slit"][:, 1]
    for sub, nimg in [(2, c.images), (8, c.images), (4, 6), (4, 24)]:
        ar, sep = train(c, field, 25, [1, 1, 0, 0], substeps=sub, terms=nimg)
        traincheck.append(("paired", "slit", 25, sub, nimg, sep, max(abs(ar[:, 1] - ref))))
    # Compare the same phase of the code in longer bursts; zero-based member 12,20,28.
    long = []
    for n, mid in [(25, 12), (41, 20), (57, 28)]:
        ar = train_data["paired", "slit"] if n == 25 else train(c, field, n, [1, 1, 0, 0])[0]
        long.append((n, mid, ar[mid, 1], ar[mid, 1] - base))
    placement = []
    for pat in ["ones", "paired"]:
        chosen = [row for row in rows if row[0] == pat and row[1] == "slit"]
        for population in ["all", "charged"]:
            residual = np.array([row[-1] for row in chosen if population == "all" or row[3] != 0])
            placement.append(
                (
                    pat,
                    population,
                    len(residual),
                    residual.min(),
                    residual.max(),
                    np.max(abs(residual)),
                    (residual @ residual / len(residual)) ** 0.5,
                )
            )
    table("placement", "pattern,population,n,min_m,max_m,max_abs_m,rms_m", placement)
    table("burst_length", "count,index,y_m,delta_m", long)
    table("train", "pattern,mode,index,q_C,absolute_t_s,flight_t_s,y_m,delta_m", rows)
    table(
        "train_checks",
        "pattern,mode,count,substeps,images,min_spacing_m,max_delta_vs_production_m",
        traincheck,
    )
    dist = c.gap * 0.01
    near = self_image(-c.gap / 2 + dist, q, c.gap, 48)
    wall = -COULOMB * q * q / (4 * dist**2)
    s.update(
        {"image_nearwall_ratio": near / wall, "image_mid": float(self_image(0, q, g, c.images))}
    )
    # Monte Carlo input ranges are assumed tolerances, not fitted experimental priors.
    rng = np.random.default_rng(c.seed)
    names = ["q", "U", "D", "f", "V"]
    spans = np.array([0.10, 0.05, 0.03, 0.01, 0.02])
    inp = 1 + rng.uniform(-1, 1, (2048, 5)) * spans
    qq, uu, dd, ff, vv = (inp * np.array([q, u, c.nozzle, c.frequency, v])).T
    rr = radius(dd, uu, ff)
    zz = ensemble(c, field, qq, uu, rr, vv)
    yy = zz[1]
    tr = zz[0]
    zfine = ensemble(c, field, qq[:32], uu[:32], rr[:32], vv[:32], steps=600)
    s["uq_step_delta"] = float(np.max(abs(zfine[1] - yy[:32])))
    s["uq_mean"] = yy.mean()
    s["uq_sd"] = yy.std(ddof=1)
    s["uq_se"] = yy.std(ddof=1) / np.sqrt(len(yy))
    table("uq_samples", "q_C,U_m_s,D_m,f_Hz,V_V,R_m,t_s,y_m", zip(qq, uu, dd, ff, vv, rr, tr, yy))
    # Ledger distinguishes the one-factor flight sweeps from the coupled-volume input bounds.
    units = {
        "gap": "m",
        "start": "m",
        "end": "m",
        "transition": "m",
        "target": "m",
        "padding": "m",
        "voltage": "V",
        "nozzle": "m",
        "jet_speed": "m/s",
        "frequency": "Hz",
        "charge": "C",
        "density": "kg/m^3",
        "viscosity": "Pa s",
        "tension": "N/m",
        "conductivity": "S/m",
        "epsilon_r": "1",
        "gas_density": "kg/m^3",
        "gas_viscosity": "Pa s",
        "gravity": "m/s^2",
        "charging_voltage": "V",
        "discharge_coefficient": "1",
    }
    spans_by_key = dict(zip(["charge", "jet_speed", "nozzle", "frequency", "voltage"], spans))
    sweeps_by_key = {
        "charge": (0, 1.5 * q),
        "voltage": (0, 1.5 * v),
        "jet_speed": (0.8 * u, 1.2 * u),
        "padding": (0.003, 0.012),
    }
    params = []
    for key, unit in units.items():
        nominal = getattr(c, key)
        span = spans_by_key.get(key, 0)
        fixed = sweeps_by_key.get(key, (nominal, nominal))
        params.append(
            (
                key,
                unit,
                nominal,
                *fixed,
                nominal * (1 - span),
                nominal * (1 + span),
                "stipulated reference input",
            )
        )
    rlo = radius(0.97 * c.nozzle, 0.95 * u, 1.01 * c.frequency)
    rhi = radius(1.03 * c.nozzle, 1.05 * u, 0.99 * c.frequency)
    params.extend(
        [
            ("R", "m", r, r, r, rlo, rhi, "one primary drop per period"),
            (
                "mass",
                "kg",
                m,
                m,
                m,
                mass(rlo, c.density),
                mass(rhi, c.density),
                "density times sphere volume",
            ),
            (
                "pressure",
                "Pa",
                s["pressure"],
                0.8**2 * s["pressure"],
                1.2**2 * s["pressure"],
                0.95**2 * s["pressure"],
                1.05**2 * s["pressure"],
                "derived hydraulic estimate; not integrated",
            ),
            (
                "plate_length",
                "m",
                c.end - c.start,
                c.end - c.start,
                c.end - c.start,
                c.end - c.start,
                c.end - c.start,
                "biased window area",
            ),
        ]
    )
    table(
        "parameters",
        "parameter,unit,nominal,one_factor_low,one_factor_high,UQ_support_low,UQ_support_high,provenance",
        params,
    )
    table(
        "uq_ranks",
        "parameter,uniform_halfwidth_relative,spearman",
        [(nm, w, spearmanr(xx, yy).statistic) for nm, w, xx in zip(names, spans, inp.T)],
    )
    table(
        "uq_quantiles",
        "count,p025_m,p50_m,p975_m",
        [(n, *np.quantile(yy[:n], [0.025, 0.5, 0.975])) for n in [256, 512, 1024, 2048]],
    )
    kr = np.linspace(0, 1.15, 1001)
    omega = np.sqrt(np.maximum(0, kr * (1 - kr**2) * iv(1, kr) / iv(0, kr)))
    tauj = np.sqrt(c.density * a**3 / c.tension)
    kf = 2 * np.pi * a * c.frequency / u
    s.update(
        {
            "ka_forced": kf,
            "ka_peak_sampled": kr[np.argmax(omega)],
            "growth_peak": max(omega) / tauj,
            "growth_forced": np.sqrt(kf * (1 - kf**2) * iv(1, kf) / iv(0, kf)) / tauj,
        }
    )
    table("stability", "ka,real_omega_per_s", zip(kr, omega / tauj))
    exp = np.genfromtxt(ROOT / "reference/ikegawa_table1.csv", delimiter=",", names=True)
    dp = 2 * radius(
        exp["nozzle_m"],
        exp["measured_speed_m_s"],
        exp["measured_speed_m_s"] / exp["measured_spacing_m"],
    )
    s.update(
        {"published_predicted_D": dp, "published_residual": dp / exp["measured_diameter_m"] - 1}
    )
    table(
        "external_check",
        "source,observed_m,predicted_m,relative_difference",
        [("Ikegawa_2014_table1", exp["measured_diameter_m"], dp, s["published_residual"])],
    )
    for key, val in s.items():
        s[key] = float(val)
    s["versions"] = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }
    (OUT / "summary.json").write_text(json.dumps(s, indent=2) + "\n")
    print("Completed tables, field and diagnostics in", OUT, flush=True)


if __name__ == "__main__":
    main()
