"""Futures contracts and the cash-futures link.

Buy a deliverable today, finance it in repo, deliver it into the future. Per 100 nominal:

    gross basis   = clean - F * CF
    carry(r)      = income - r * W          income: coupon accrued to delivery
    net basis(r)  = gross basis - carry(r)  W: financing weight, (dirty * days - coupon-days) / 360
    implied repo  = the r where net basis = 0, so net basis(r) = (r - implied repo) * W

Repo is a money-market rate (ACT/360).
"""
from dataclasses import dataclass
from datetime import date

from .bonds import Bond, accrued_interest, next_coupon_amount, next_coupon_date
from .contracts import CONTRACTS
from .dates import delivery_date, last_trading_date


@dataclass(frozen=True)
class FuturesContract:
    product: str  # e.g. "FGBS"
    year: int
    month: int

    @property
    def delivery(self) -> date:
        return delivery_date(self.year, self.month)

    @property
    def last_trading(self) -> date:
        return last_trading_date(self.year, self.month)

    @property
    def notional_coupon(self) -> float:
        return CONTRACTS[self.product]["notional_coupon"]

    def __str__(self) -> str:
        return f"{self.product} {self.year}-{self.month:02d}"


def coupons_between(bond: Bond, start: date, end: date) -> list[tuple[date, float]]:
    """Coupons paid after start and up to end, as (payment date, amount per 100)."""
    coupons = []
    d = start
    while True:
        pay = next_coupon_date(bond, d)
        if pay > end:
            return coupons
        coupons.append((pay, next_coupon_amount(bond, d)))
        d = pay


def carry_terms(bond: Bond, dirty: float, settle: date, delivery: date) -> tuple[float, float]:
    """Coupon income to delivery and financing weight W, both per 100.

    Coupons received before delivery are reinvested at repo, hence their days come off W.
    """
    coupons = coupons_between(bond, settle, delivery)
    income = (accrued_interest(bond, delivery) - accrued_interest(bond, settle)
              + sum(amount for _, amount in coupons))
    weight = (dirty * (delivery - settle).days
              - sum(amount * (delivery - pay).days for pay, amount in coupons)) / 360
    return income, weight


def forward_dirty_price(bond: Bond, dirty: float, settle: date, delivery: date, repo: float) -> float:
    """Cost of the bond at delivery once financed in repo, net of coupons received."""
    forward = dirty * (1 + repo * (delivery - settle).days / 360)
    for pay, amount in coupons_between(bond, settle, delivery):
        forward -= amount * (1 + repo * (delivery - pay).days / 360)
    return forward


def fair_futures_price(bond: Bond, dirty: float, settle: date, contract: FuturesContract,
                       repo: float, cf: float) -> float:
    """Futures price at which delivering this bond breaks even at a given repo rate."""
    forward = forward_dirty_price(bond, dirty, settle, contract.delivery, repo)
    return (forward - accrued_interest(bond, contract.delivery)) / cf


def implied_repo(bond: Bond, dirty: float, settle: date, contract: FuturesContract,
                 futures_price: float, cf: float) -> float:
    """Repo rate at which buying the bond today and delivering it breaks even."""
    income, weight = carry_terms(bond, dirty, settle, contract.delivery)
    clean = dirty - accrued_interest(bond, settle)
    return (futures_price * cf + income - clean) / weight
