"""Run a bound GDS grid through PSUU without choosing a design policy."""

from gds_analysis.psuu import (
    KPI,
    Discrete,
    GridSearchOptimizer,
    ParameterSpace,
    Sweep,
    SweepResults,
    final_value,
)

from gds_sim import Simulation


def sweep(simulation: Simulation) -> SweepResults:
    """Return final state metrics and complete trajectories for each grid point."""
    model = simulation.model
    if not model.params:
        raise ValueError("PSUU requires at least one parameter axis")
    return Sweep(
        model=model,
        space=ParameterSpace(
            params={
                key: Discrete(values=tuple(values))
                for key, values in model.params.items()
            }
        ),
        optimizer=GridSearchOptimizer(),
        timesteps=simulation.timesteps,
        runs=simulation.runs,
        kpis=[KPI(name=k, metric=final_value(k)) for k in model.initial_state],
    ).run()
