"""SI kernel for a guarded, translationally invariant CIJ deflector."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.fft import dstn, idstn
from scipy.integrate import solve_ivp

ROOT = Path(__file__).resolve().parents[1]
EPS = 8.8541878128e-12
COULOMB = 1 / (4 * np.pi * EPS)


def config():
    return SimpleNamespace(**json.loads((ROOT / "config/baseline.json").read_text()))


def radius(diameter, speed, frequency):
    return (3 * diameter**2 * speed / (16 * frequency)) ** (1 / 3)


def mass(radius_, density):
    return 4 * np.pi * radius_**3 * density / 3


def window(c, x):
    """Continuous potential trace; endpoints refer to transition midpoints."""
    ramp = lambda z: np.clip(z / c.transition + 0.5, 0, 1)
    return ramp(x - c.start) - ramp(x - c.end)


def dirichlet(x, y, boundary):
    """Five-point discrete Laplace problem, Dirichlet data on all four sides."""
    hx, hy = x[1] - x[0], y[1] - y[0]
    b = boundary.copy()
    rhs = np.zeros((len(x) - 2, len(y) - 2))
    rhs[0] += b[0, 1:-1] / hx**2
    rhs[-1] += b[-1, 1:-1] / hx**2
    rhs[:, 0] += b[1:-1, 0] / hy**2
    rhs[:, -1] += b[1:-1, -1] / hy**2
    px = np.arange(1, len(x) - 1) * np.pi / (2 * (len(x) - 1))
    py = np.arange(1, len(y) - 1) * np.pi / (2 * (len(y) - 1))
    eig = (2 * np.sin(px) / hx)[:, None] ** 2 + (2 * np.sin(py) / hy)[None, :] ** 2
    b[1:-1, 1:-1] = idstn(dstn(rhs, type=1) / eig, type=1)
    return b


class Field:
    """Unit-voltage field on a rectangular regular grid; axes ordered x,y."""

    def __init__(self, x, y, phi):
        self.x, self.y, self.phi = x, y, phi
        self.dx, self.dy = x[1] - x[0], y[1] - y[0]
        ex, ey = np.gradient(-phi, self.dx, self.dy, edge_order=2)
        self.e = np.stack((ex, ey), axis=-1)

    @classmethod
    def solve(cls, c, h, padding=None):
        pad = c.padding if padding is None else padding
        x = np.linspace(-pad, c.target + pad, round((c.target + 2 * pad) / h) + 1)
        y = np.linspace(-c.gap / 2, c.gap / 2, round(c.gap / h) + 1)
        b = np.zeros((len(x), len(y)))
        b[:, 0], b[:, -1] = window(c, x) / 2, -window(c, x) / 2
        return cls(x, y, dirichlet(x, y, b))

    def at(self, x, y):
        x, y = np.broadcast_arrays(x, y)
        if np.any((x < self.x[0]) | (x > self.x[-1]) | (y < self.y[0]) | (y > self.y[-1])):
            raise ValueError("Field request outside the channel")
        ix = np.clip(np.floor((x - self.x[0]) / self.dx).astype(int), 0, len(self.x) - 2)
        iy = np.clip(np.floor((y - self.y[0]) / self.dy).astype(int), 0, len(self.y) - 2)
        a = ((x - self.x[ix]) / self.dx)[..., None]
        b = ((y - self.y[iy]) / self.dy)[..., None]
        return (1 - a) * ((1 - b) * self.e[ix, iy] + b * self.e[ix, iy + 1]) + a * (
            (1 - b) * self.e[ix + 1, iy] + b * self.e[ix + 1, iy + 1]
        )


def self_image(y, q, gap, terms):
    """Normal force of a particle's own reflected images in a conducting slit."""
    offset = (2 * np.arange(1, terms + 1) - 1) * gap
    plus = 2 * np.asarray(y)[..., None] + offset
    minus = 2 * np.asarray(y)[..., None] - offset
    return -COULOMB * q**2 * np.sum(plus / abs(plus) ** 3 + minus / abs(minus) ** 3, axis=-1)


def green_force(position, charge, gap, terms, images=True):
    """3-D Coulomb force evaluated in z=0. Slit reaction split from direct field."""
    x, y = position.T
    dx = x[:, None] - x
    dy = y[:, None] - y
    dist2 = dx**2 + dy**2
    np.fill_diagonal(dist2, np.inf)
    inv = dist2 ** (-1.5)
    ax, ay = dx * inv, dy * inv
    if images:
        # Two reflected-image families, symmetric about the slit midplane.
        # Even offsets +2ng and -2ng; odd offsets ±(2n-1)g.
        for k in range(1, terms + 1):
            for sign in (-1, 1):
                de = dy + sign * 2 * k * gap
                do = y[:, None] + y + sign * (2 * k - 1) * gap
                ei = (dx**2 + de**2) ** (-1.5)
                oi = (dx**2 + do**2) ** (-1.5)
                ax += dx * (ei - oi)
                ay += de * ei - do * oi
    weights = COULOMB * charge[:, None] * charge
    return np.column_stack(((ax * weights).sum(1), (ay * weights).sum(1)))


def drag_rate(c, r, speed, law):
    beta = 9 * c.gas_viscosity / (2 * c.density * r**2)
    if law == "none":
        return 0.0
    if law == "stokes":
        return beta
    if law != "SN":
        raise ValueError(law)
    re = 2 * r * c.gas_density * speed / c.gas_viscosity
    return beta * (1 + 0.15 * re**0.687)


def flight(
    c,
    field,
    *,
    q=None,
    u=None,
    r=None,
    v=None,
    law="SN",
    profile="FD",
    images=True,
    gravity=True,
    rtol=2e-9,
    trace=False,
    gas_u=0.0
):
    """Adaptive integration in x, stops precisely on the observation plane.
    Field-off and top-hat use exactly segmented intervals for discontinuities."""
    if profile not in {"FD", "box", "off"}:
        raise ValueError("Select an FD, box or off field profile")
    q = c.charge if q is None else q
    u = c.jet_speed if u is None else u
    r = radius(c.nozzle, c.jet_speed, c.frequency) if r is None else r
    v = c.voltage if v is None else v
    m = mass(r, c.density)
    start = [0.0, 0.0, u, 0.0]
    segments = [0, c.start, c.end, c.target] if profile == "box" else [0, c.target]
    curves = []
    for lo, hi in zip(segments, segments[1:]):

        def rhs(x, s):
            t, y, ux, uy = s
            if ux <= 0 or abs(y) + r >= c.gap / 2:
                raise ValueError("Trajectory outside supported advancing, wall-clear regime")
            if profile == "FD":
                ex, ey = field.at(x, y) * v
            else:
                ex, ey = 0.0, v / c.gap if lo == c.start and profile == "box" else 0.0
            beta = drag_rate(c, r, np.hypot(ux - gas_u, uy), law)
            ay = q * ey / m - beta * uy - (c.gravity if gravity else 0.0)
            if images:
                ay += self_image(y, q, c.gap, c.images) / m
            return [1 / ux, uy / ux, (q * ex / m - beta * (ux - gas_u)) / ux, ay / ux]

        sol = solve_ivp(
            rhs,
            (lo, hi),
            start,
            method="DOP853",
            rtol=rtol,
            atol=np.array([1e-11, 1e-11, 1e-7, 1e-7]) * rtol / 2e-9,
            max_step=min(hi - lo, 0.0002),
            dense_output=trace,
        )
        if not sol.success:
            raise RuntimeError(sol.message)
        if trace:
            xs = np.linspace(lo, hi, round(500 * (hi - lo) / c.target) + 1)
            curves.append(np.column_stack((xs, sol.sol(xs).T))[int(bool(curves)) :])
        start = sol.y[:, -1]
    return np.vstack(curves) if trace else start


def ensemble(c, field, q, u, r, v, steps=300):
    """RK4 in x for simultaneous independent single-drop scenarios."""
    m = mass(r, c.density)
    z = np.stack([np.zeros_like(u), np.zeros_like(u), u, np.zeros_like(u)])

    def rhs(x, z):
        _, y, ux, uy = z
        if np.any((ux <= 0) | (np.abs(y) + r >= c.gap / 2)):
            raise ValueError("Ensemble left flight regime")
        ex, ey = field.at(x, y).T * v
        d = drag_rate(c, r, np.hypot(ux, uy), "SN")
        return np.stack(
            (
                1 / ux,
                uy / ux,
                (q * ex / m - d * ux) / ux,
                (q * ey / m + self_image(y, q, c.gap, c.images) / m - d * uy - c.gravity) / ux,
            )
        )

    h = c.target / steps
    for i in range(steps):
        x = i * h
        k1 = rhs(x, z)
        k2 = rhs(x + h / 2, z + h * k1 / 2)
        k3 = rhs(x + h / 2, z + h * k2 / 2)
        k4 = rhs(x + h, z + h * k3)
        z += h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
    return z


def train(c, field, n, pattern, substeps=4, mode="slit", terms=None):
    """Synchronous midpoint integration; injection clock is resolved exactly.
    Remove at target on first crossing, interpolate the crossing coordinate."""
    if mode not in {"slit", "free", "alone"}:
        raise ValueError("Select slit, free or alone electrostatic interactions")
    terms = c.images if terms is None else terms
    r = radius(c.nozzle, c.jet_speed, c.frequency)
    m = mass(r, c.density)
    q = c.charge * np.resize(np.asarray(pattern, dtype=float), n)
    z = np.zeros((n, 4))
    z[:, 2] = c.jet_speed
    arrival = np.full((n, 2), np.nan)
    dt = 1 / (c.frequency * substeps)
    minsep = np.inf

    def rhs(state, ids):
        pos, vel = state[:, :2], state[:, 2:]
        if np.any(np.abs(pos[:, 1]) + r >= c.gap / 2):
            raise ValueError("Wall collision")
        if len(ids) > 1 and np.min(np.diff(np.sort(pos[:, 0]))) < 2 * r:
            ds = pos[:, None, :] - pos
            d2 = (ds**2).sum(2)
            np.fill_diagonal(d2, np.inf)
            if d2.min() <= (2 * r) ** 2:
                raise ValueError("Drop contact")
        d = drag_rate(c, r, np.linalg.norm(vel, axis=1), "SN")
        a = (q[ids, None] * c.voltage / m) * field.at(pos[:, 0], pos[:, 1]) - vel * d[:, None]
        a[:, 1] -= c.gravity
        if mode == "alone":
            a[:, 1] += self_image(pos[:, 1], q[ids], c.gap, terms) / m
        else:
            a += green_force(pos, q[ids], c.gap, terms, images=mode == "slit") / m
        return np.column_stack((vel, a))

    for k in range((n + int(c.frequency * 0.003)) * substeps):
        ids = np.flatnonzero((np.arange(n) * substeps <= k) & np.isnan(arrival[:, 0]))
        if not len(ids):
            break
        prev = z[ids]
        if len(ids) > 1:
            ds = prev[:, None, :2] - prev[None, :, :2]
            d2 = (ds**2).sum(2)
            np.fill_diagonal(d2, np.inf)
            minsep = min(minsep, d2.min() ** 0.5)
        half = prev + dt / 2 * rhs(prev, ids)
        new = prev + dt * rhs(half, ids)
        z[ids] = new
        hit = new[:, 0] >= c.target
        frac = (c.target - prev[hit, 0]) / (new[hit, 0] - prev[hit, 0])
        arrival[ids[hit], 0] = (k + frac) * dt
        arrival[ids[hit], 1] = prev[hit, 1] + frac * (new[hit, 1] - prev[hit, 1])
    if not np.isfinite(arrival).all():
        raise RuntimeError("Incomplete train")
    return arrival, minsep
