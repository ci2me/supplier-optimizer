"""Pyomo model: allocate units across suppliers to minimise cost."""

from dataclasses import dataclass
from typing import Any

from pyomo.environ import (
    Binary,
    ConcreteModel,
    Constraint,
    NonNegativeIntegers,
    Objective,
    Param,
    Set,
    SolverFactory,
    Var,
    minimize,
    value,
)
from pyomo.opt import TerminationCondition


@dataclass
class Supplier:
    name: str
    unit_price: float
    units_available: int
    delivery_days: int
    quality_score: float


@dataclass
class SupplierAllocation:
    name: str
    unit_price: float
    units_ordered: int
    units_available: int
    delivery_days: int
    quality_score: float


@dataclass
class SolveResult:
    success: bool
    message: str
    allocations: list[SupplierAllocation]
    total_cost: float
    total_units: int
    avg_quality: float
    max_delivery: int


def _solve_core(
    suppliers: list[Supplier],
    units_required: int,
    budget: float | None,
    min_avg_quality: float,
    max_delivery_days: int,
) -> tuple[bool, dict[int, int], float]:
    """
    Build and solve the MIP. If budget is None, omit the budget cap (min-cost probe).
    Returns (ok, quantities_by_index, objective_cost).
    """
    n = len(suppliers)
    unit_prices = [s.unit_price for s in suppliers]
    caps = [s.units_available for s in suppliers]
    delivery = [s.delivery_days for s in suppliers]
    quality = [s.quality_score for s in suppliers]
    model = ConcreteModel(name="supplier_allocation")
    model.I = Set(initialize=range(n))

    model.unit_price = Param(model.I, initialize=lambda m, i: unit_prices[i])
    model.cap = Param(model.I, initialize=lambda m, i: caps[i])
    model.delivery = Param(model.I, initialize=lambda m, i: delivery[i])
    model.quality = Param(model.I, initialize=lambda m, i: quality[i])

    def q_bounds(m, i):
        return (0, caps[i])

    model.q = Var(model.I, domain=NonNegativeIntegers, bounds=q_bounds)
    model.y = Var(model.I, domain=Binary)

    model.obj = Objective(
        expr=sum(model.unit_price[i] * model.q[i] for i in model.I),
        sense=minimize,
    )

    model.demand = Constraint(
        expr=sum(model.q[i] for i in model.I) >= units_required
    )

    def use_supplier(m, i):
        return m.q[i] <= m.cap[i] * m.y[i]

    model.use_supplier = Constraint(model.I, rule=use_supplier)

    def delivery_limit(m, i):
        return m.delivery[i] <= max_delivery_days + 1000 * (1 - m.y[i])

    model.delivery_limits = Constraint(model.I, rule=delivery_limit)

    model.quality_rule = Constraint(
        expr=sum(
            (model.quality[i] - min_avg_quality) * model.q[i] for i in model.I
        )
        >= 0
    )

    if budget is not None:
        model.budget = Constraint(
            expr=sum(model.unit_price[i] * model.q[i] for i in model.I) <= budget
        )

    solver = SolverFactory("glpk")
    if not solver.available():
        return False, {}, 0.0

    result = solver.solve(model, tee=False)
    term = result.solver.termination_condition
    if term not in (TerminationCondition.optimal, TerminationCondition.feasible):
        return False, {}, 0.0

    quantities = {i: int(round(value(model.q[i]))) for i in model.I}
    cost = sum(unit_prices[i] * quantities[i] for i in model.I)
    return True, quantities, cost


def _min_feasible_cost(
    suppliers: list[Supplier],
    units_required: int,
    min_avg_quality: float,
    max_delivery_days: int,
) -> float | None:
    """Lowest cost to buy units_required, ignoring budget. None if impossible."""
    if not suppliers:
        return None
    ok, _, cost = _solve_core(
        suppliers, units_required, None, min_avg_quality, max_delivery_days
    )
    return cost if ok else None


def diagnose_infeasibility(
    suppliers: list[Supplier],
    units_required: int,
    budget: float,
    min_avg_quality: float,
    max_delivery_days: int,
) -> str:
    """Explain why no solution exists."""
    if units_required <= 0:
        return "Units required must be at least 1."

    if not suppliers:
        return "Add at least one supplier."

    on_time = [s for s in suppliers if s.delivery_days <= max_delivery_days]
    stock_on_time = sum(s.units_available for s in on_time)
    if stock_on_time < units_required:
        return (
            f"Not enough stock within your delivery limit: suppliers that deliver in "
            f"{max_delivery_days} days or fewer can supply {stock_on_time} units, but you "
            f"need {units_required}. Increase max delivery days or add suppliers with more stock."
        )

    min_cost = _min_feasible_cost(
        suppliers, units_required, min_avg_quality, max_delivery_days
    )
    if min_cost is None:
        return (
            f"Cannot meet the minimum average quality of {min_avg_quality} while sourcing "
            f"{units_required} units within {max_delivery_days} days. Lower the quality "
            "threshold or relax delivery."
        )

    if min_cost > budget:
        return (
            f"Your constraints are too tight: buying {units_required} units costs at least "
            f"€{min_cost:,.2f} under your quality and delivery rules, but your budget is only "
            f"€{budget:,.2f}. For example, the cheapest feasible mix still exceeds the budget. "
            "Try increasing the budget, reducing units required, or relaxing quality or delivery."
        )

    return (
        "No combination of suppliers satisfies all constraints at once. Try increasing the "
        "budget, lowering minimum quality, extending max delivery, or reducing units required."
    )


def solve(
    suppliers: list[Supplier],
    units_required: int,
    budget: float,
    min_avg_quality: float,
    max_delivery_days: int,
) -> SolveResult:
    empty = SolveResult(
        success=False,
        message="",
        allocations=[],
        total_cost=0.0,
        total_units=0,
        avg_quality=0.0,
        max_delivery=0,
    )

    if not suppliers:
        empty.message = "Add at least one supplier."
        return empty

    if units_required <= 0:
        empty.message = "Units required must be at least 1."
        return empty

    solver = SolverFactory("glpk")
    if not solver.available():
        empty.message = (
            "GLPK solver not found. Install GLPK and ensure it is on your PATH."
        )
        return empty

    ok, quantities, cost = _solve_core(
        suppliers, units_required, budget, min_avg_quality, max_delivery_days
    )

    if not ok:
        empty.message = diagnose_infeasibility(
            suppliers, units_required, budget, min_avg_quality, max_delivery_days
        )
        return empty

    allocations: list[SupplierAllocation] = []
    total_units = 0
    quality_weighted = 0.0
    max_del = 0

    for i, s in enumerate(suppliers):
        qty = quantities.get(i, 0)
        if qty <= 0:
            continue
        allocations.append(
            SupplierAllocation(
                name=s.name,
                unit_price=s.unit_price,
                units_ordered=qty,
                units_available=s.units_available,
                delivery_days=s.delivery_days,
                quality_score=s.quality_score,
            )
        )
        total_units += qty
        quality_weighted += s.quality_score * qty
        max_del = max(max_del, s.delivery_days)

    avg_quality = quality_weighted / total_units if total_units else 0.0

    return SolveResult(
        success=True,
        message=f"Optimal plan: {total_units} units from {len(allocations)} supplier(s).",
        allocations=allocations,
        total_cost=cost,
        total_units=total_units,
        avg_quality=avg_quality,
        max_delivery=max_del,
    )


def parse_suppliers(rows: list[dict[str, Any]]) -> list[Supplier]:
    """Build Supplier list from form/API payloads."""
    out: list[Supplier] = []
    for row in rows:
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        out.append(
            Supplier(
                name=name,
                unit_price=float(row["unit_price"]),
                units_available=int(row["units_available"]),
                delivery_days=int(row["delivery_days"]),
                quality_score=float(row["quality_score"]),
            )
        )
    return out
