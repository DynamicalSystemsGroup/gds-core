# Quick Start

Install [gds-framework](install.md) and run the Python blocks in order.
This example checks the wiring of a susceptible, infected and recovered
(SIR) model. It does not simulate an epidemic.

## Define Blocks

Every block has a **name**, an **interface** (typed ports), and a **role** that constrains its port layout.

```python
from gds import BoundaryAction, Policy, Mechanism, interface

sensor = BoundaryAction(
    name="Contact Process",
    interface=interface(forward_out=["Contact Signal"]),
)

policy = Policy(
    name="Infection Policy",
    interface=interface(
        forward_in=["Contact Signal"],
        forward_out=["Susceptible Delta", "Infected Delta", "Recovered Delta"],
    ),
)

def update_count(group):
    return Mechanism(
        name=f"Update {group}",
        interface=interface(
            forward_in=[f"{group} Delta"],
            forward_out=[f"{group} Count"],
        ),
        updates=[(group, "count")],
    )


update_s = update_count("Susceptible")
update_i = update_count("Infected")
update_r = update_count("Recovered")
```

Each mechanism receives the change for one group and exposes its updated count.

## Compose

Chain blocks with `>>` (sequential) and `|` (parallel). Types are checked at construction time.

```python
system = sensor >> policy >> (update_s | update_i | update_r)
```

## Compile & Verify

```python
from gds import compile_system, verify

ir = compile_system("SIR Epidemic", system)
report = verify(ir)
print(f"{report.checks_passed}/{report.checks_total} checks passed")
```

Expect `18/18 checks passed`. These checks cover the compiled structure.

## Four Composition Operators

| Operator | Name | Direction | Use Case |
|---|---|---|---|
| `>>` | Sequential | Forward | Pipeline stages |
| `\|` | Parallel | Independent | Concurrent updates |
| `.feedback()` | Feedback | Backward (within evaluation) | Cost signals, constraints |
| `.loop()` | Temporal | Forward (across temporal boundaries) | Recurrence, convergence |

## Next Steps

- [Architecture](../guide/architecture.md) — understand the two-layer design
- [Blocks & Roles](../guide/blocks.md) — role constraints and composition
- [Examples](../../examples/learning-path.md) — follow the example sequence
