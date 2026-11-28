"""Heston (1993) characteristic function of the log-forward-moneyness X_T = ln(S_T / F_T).

phi(z) = E[exp(i z X_T)], martingale-normalised so that phi(-i) = 1.
Uses the numerically stable "little Heston trap" formulation (Albrecher et al., 2007),
which avoids the branch-cut discontinuities of the original 1993 expression.

Parameters: v0 (initial variance), kappa (mean-reversion speed), theta (long-run
variance), sigma (vol-of-vol), rho (spot/variance correlation).  ``z`` may be real or
complex (the engine evaluates it at z = -i and along complex shifts).
"""
import numpy as np


def heston_cf(z, T, v0, kappa, theta, sigma, rho):
    z = np.asarray(z, dtype=complex)
    s2 = sigma * sigma
    b = kappa - 1j * rho * sigma * z
    d = np.sqrt(b * b + s2 * (z * z + 1j * z))
    g = (b - d) / (b + d)
    e = np.exp(-d * T)
    one_ge = 1.0 - g * e
    C = (kappa * theta / s2) * ((b - d) * T - 2.0 * np.log(one_ge / (1.0 - g)))
    D = ((b - d) / s2) * (1.0 - e) / one_ge
    return np.exp(C + D * v0)
