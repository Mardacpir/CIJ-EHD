"""Render vector publication figures and high-resolution raster copies from archived SI data."""

import csv
import json
import os

os.environ.setdefault("MPLBACKEND", "Agg")
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from model import ROOT, config

c = config()
inp = ROOT / "results"
out = ROOT / "figures"
out.mkdir(exist_ok=True)
mpl.rcParams.update(
    {
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 10,
        "legend.fontsize": 8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#6b777b",
        "axes.labelcolor": "#25343b",
        "text.color": "#25343b",
        "xtick.color": "#47565e",
        "ytick.color": "#47565e",
        "legend.frameon": False,
        "axes.titlelocation": "left",
        "pdf.fonttype": 42,
        "savefig.facecolor": "white",
        "font.family": "DejaVu Sans",
        "svg.hashsalt": "cij-ehd",
    }
)
teal = "#007c7b"
orange = "#b65024"
blue = "#345b91"
gray = "#81919a"
purple = "#704b85"


def rows(name):
    with (inp / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def col(data, key):
    return np.array([float(d[key]) for d in data])


def save(fig, name):
    fig.savefig(
        out / (name + ".pdf"),
        bbox_inches="tight",
        pad_inches=0.06,
        metadata={"CreationDate": None, "ModDate": None},
    )
    fig.savefig(out / (name + ".png"), dpi=320, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


def panels(n=2, height=2.65):
    return plt.subplots(1, n, figsize=(7.25, height), constrained_layout=True, squeeze=False)


def grid(ax):
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)


def main():
    s = json.loads((inp / "summary.json").read_text())
    f = np.load(inp / "field_unit.npz")
    x = f["x_m"]
    y = f["y_m"]
    fig, axes = plt.subplots(
        2,
        1,
        figsize=(7.2, 4.05),
        constrained_layout=True,
        gridspec_kw={"height_ratios": [1.35, 1]},
    )
    left = max(x[0], -c.gap / 2) * 1e3
    right = min(x[-1], c.target + c.gap / 4) * 1e3
    start, end, target = np.array([c.start, c.end, c.target]) * 1e3
    wall = c.gap * 1e3 / 2
    voltage_scale = max(abs(c.voltage) / 2, 1.0)
    ax = axes[0]
    keep = (x * 1e3 >= left) & (x * 1e3 <= right)
    im = ax.pcolormesh(
        x[keep] * 1e3,
        y * 1e3,
        f["phi_per_volt"][keep].T * c.voltage,
        cmap="RdBu_r",
        rasterized=True,
        shading="auto",
        vmin=-voltage_scale,
        vmax=voltage_scale,
    )
    ax.streamplot(
        x[keep] * 1e3,
        y * 1e3,
        f["ex_per_m"][keep].T,
        f["ey_per_m"][keep].T,
        color="#59636a",
        linewidth=0.47,
        density=(1.1, 0.52),
        arrowsize=0.6,
    )
    ax.plot([start, end], [-wall, -wall], lw=3, color=orange)
    ax.plot([start, end], [wall, wall], lw=3, color=blue)
    ax.axvline(0, color="black", ls=":", lw=1)
    ax.axvline(target, color="black", ls=":", lw=1)
    ax.set(
        ylabel="y (mm)",
        title="a   Potential and electric field lines",
        xlim=(left, right),
        ylim=(-1.05 * wall, 1.05 * wall),
    )
    fig.colorbar(im, ax=ax, label="Potential (V)", fraction=0.035, pad=0.015)
    ax = axes[1]
    idx = np.argmin(abs(y))
    ax.plot(x * 1e3, f["ey_per_m"][:, idx] * c.gap, color=teal, label="Finite-difference field")
    ax.plot(
        [left, start, start, end, end, right],
        [0, 0, 1, 1, 0, 0],
        color=orange,
        ls="--",
        label="Uniform window",
    )
    ax.axvline(0, color="black", ls=":", lw=0.7)
    ax.axvline(target, color="black", ls=":", lw=0.7)
    ax.set(
        xlim=(left, right),
        xlabel="Flight coordinate x (mm)",
        ylabel=r"$E_y g/\Delta V$",
        title="b   Midplane field",
    )
    grid(ax)
    ax.legend(loc="upper right")
    save(fig, "01_field")
    tr = rows("traces")
    abl = rows("ablation")
    fig, axs = panels(height=2.95)
    ax, b = axs[0]
    for name, label, color, style in [
        ("FD_SN_image", "FD + drag + images", teal, "-"),
        ("box_inviscid", "Uniform, ballistic", orange, "--"),
    ]:
        rr = [d for d in tr if d["case"] == name]
        ax.plot(col(rr, "t_s") * 1e3, col(rr, "y_m") * 1e6, style, color=color, label=label)
    ax.set(xlabel="Flight time (ms)", ylabel="Transverse position (µm)", title="a   Single drop")
    grid(ax)
    ax.legend()
    labels = [
        "Box, ballistic",
        "FD, ballistic",
        "Box, finite-Re",
        "FD, Stokes",
        "FD, finite-Re",
        "FD, finite-Re + image",
    ]
    yy = col(abl, "y_m") * 1e6
    diff = yy - yy[0]
    b.barh(np.arange(6), diff, color=[gray, blue, orange, purple, teal, teal])
    b.set_yticks(np.arange(6), labels)
    b.invert_yaxis()
    b.axvline(0, color="#56636b", lw=0.8)
    b.set(xlabel="Shift from box ballistic (µm)", title="b   Endpoint model increments")
    save(fig, "02_flight")
    fig, axs = panels(height=2.8)
    a, b = axs[0]
    sw = rows("sweep")
    vrows = [d for d in sw if d["parameter"] == "V"]
    a.plot(col(vrows, "input_SI") / 1e3, col(vrows, "y_m") * 1e6, "o-", color=teal, ms=4)
    a.set(
        xlabel="Plate voltage difference (kV)",
        ylabel="Impact coordinate (µm)",
        title="a   Voltage response",
    )
    grid(a)
    for name, label, color, marker in [
        ("q_m", "Charge-to-mass ratio", blue, "o"),
        ("U", "Launch speed", orange, "s"),
    ]:
        dd = [d for d in sw if d["parameter"] == name]
        b.plot(
            col(dd, "factor"), col(dd, "y_m") * 1e6, marker=marker, color=color, ms=4, label=label
        )
    b.set(
        xlabel="Input / nominal input",
        ylabel="Impact coordinate (µm)",
        title="b   Fixed-radius perturbations",
    )
    grid(b)
    b.legend()
    save(fig, "03_sweep")
    fig, axs = panels(height=2.85)
    a, b = axs[0]
    data = rows("train")
    for pat, color, label in [("ones", orange, "All charged"), ("paired", teal, "1100 code")]:
        d = [r for r in data if r["pattern"] == pat and r["mode"] == "slit"]
        a.plot(
            col(d, "index") + 1,
            col(d, "delta_m") * 1e6,
            "o-",
            ms=3,
            lw=1,
            color=color,
            label=label,
        )
    a.axhline(0, color=gray, lw=0.7)
    a.set(
        xlabel="Emission order",
        ylabel="Placement residual (µm)",
        title="a   Code-dependent placement",
    )
    a.legend()
    grid(a)
    d = [r for r in data if r["pattern"] == "paired" and r["mode"] == "slit"]
    d2 = [r for r in data if r["pattern"] == "paired" and r["mode"] == "free"]
    b.axhline(0, color=gray, lw=0.7)
    b.plot(
        col(d, "index") + 1, (col(d, "y_m") - col(d2, "y_m")) * 1e6, "o-", ms=3, lw=1, color=purple
    )
    b.set(
        xlabel="Emission order",
        ylabel="Slit minus free space (µm)",
        title="b   Full conductor correction",
    )
    grid(b)
    save(fig, "04_train")
    fig, axs = panels(height=2.7)
    a, b = axs[0]
    uq = rows("uq_samples")
    qq = rows("uq_quantiles")[-1]
    rr = rows("uq_ranks")
    a.hist(col(uq, "y_m") * 1e6, bins=30, color=teal, edgecolor="white", lw=0.45)
    for key in ["p025_m", "p975_m"]:
        a.axvline(float(qq[key]) * 1e6, color=orange, ls="--", lw=1.25)
    a.set(
        xlabel="Single-drop impact (µm)",
        ylabel="Draws per bin",
        title="a   Assumed input tolerances",
    )
    grid(a)
    vals = col(rr, "spearman")
    order = np.argsort(abs(vals))
    b.barh(range(5), vals[order], color=[orange if v < 0 else teal for v in vals[order]])
    b.set_yticks(
        range(5),
        np.array(["Charge", "Speed", "Jet diameter", "Frequency", "Plate voltage"])[order],
    )
    b.set(xlim=(-1, 1), xlabel="Spearman rank correlation", title="b   Monotone sensitivity")
    b.axvline(0, color=gray, lw=0.8)
    save(fig, "05_uncertainty")
    fig, axs = panels(height=2.7)
    a, b = axs[0]
    d = rows("stability")
    ka = col(d, "ka")
    a.plot(ka, col(d, "real_omega_per_s") / 1e3, color=teal)
    a.axvline(s["ka_forced"], ls="--", color=orange, label="Forced mode")
    a.set(
        xlabel="Wavenumber × jet radius, ka",
        ylabel="Growth rate (10³ s⁻¹)",
        title="a   Uncharged inviscid cylinder",
    )
    grid(a)
    a.legend()
    r = np.linspace(20e-6, 62e-6, 200)
    limit = 8 * np.pi * np.sqrt(8.8541878128e-12 * c.tension * r**3)
    b.plot(r * 1e6, limit * 1e12, color=blue, label="Isolated Rayleigh limit")
    b.plot(s["R"] * 1e6, c.charge * 1e12, "o", color=orange, label="Nominal drop")
    b.set(
        xlabel="Drop radius (µm)",
        ylabel="Charge magnitude (pC)",
        title="b   Charge stability screen",
        ylim=(0, None),
    )
    b.legend()
    grid(b)
    save(fig, "06_stability")
    d = rows("mesh")
    h = col(d, "h_m") * 1e6
    err = col(d, "harmonic_Linf")
    fig, axs = panels(height=2.7)
    a, b = axs[0]
    a.loglog(h, err, "o-", color=teal, label="Measured")
    a.loglog(h, err[-1] * (h / h[-1]) ** 2, "--", color=orange, label="Second order")
    a.set(
        xlabel="Grid spacing (µm)",
        ylabel="Max potential error / amplitude",
        title="a   Harmonic verification",
    )
    a.legend()
    grid(a)
    diff = (col(d, "y_m") - col(d, "y_m")[-1]) * 1e9
    b.plot(h, diff, "s-", color=blue)
    b.set(
        xlabel="Grid spacing (µm)",
        ylabel="Shift from finest grid (nm)",
        title="b   Physical impact observable",
    )
    grid(b)
    save(fig, "07_verification")


if __name__ == "__main__":
    main()
