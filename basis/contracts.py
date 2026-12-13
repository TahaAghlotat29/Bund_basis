"""Eurex German bond futures and the specs that matter for the basis.

Source: Eurex contract specifications. The Buxl notional coupon is 4%, not 6%:
every Buxl conversion factor is wrong if this is missed.
"""

CONTRACTS = {
    "FGBS": {"name": "Schatz", "notional_coupon": 6.0, "maturity_window": (1.75, 2.25)},
    "FGBM": {"name": "Bobl", "notional_coupon": 6.0, "maturity_window": (4.5, 5.5)},
    "FGBL": {"name": "Bund", "notional_coupon": 6.0, "maturity_window": (8.5, 10.5)},
    "FGBX": {"name": "Buxl", "notional_coupon": 4.0, "maturity_window": (24.0, 35.0)},
}
PRODUCTS = {code: spec["name"] for code, spec in CONTRACTS.items()}

CONTRACT_SIZE = 100_000  # EUR nominal per contract
DELIVERY_MONTHS = (3, 6, 9, 12)
LIVE = (2026, 12)        # front contract covered by the live data
