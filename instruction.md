Repair `/app/planner/engine.py`, the inventory simulation engine for a warehouse and its stores. It handles ordinary replenishment, dated shelf-limited stock, and shipment decisions from incomplete demand observations. The old ledgers have long-history defects, while the experiment must produce a shared adaptive policy rather than separate perfect-information plans.

`/app/SPEC.md` defines the required behavior and JSON fields. The public examples are `/app/data/example.json`, `/app/data/age_example.json`, and `/app/data/experiment_example.json`, each with a corresponding `_expected.json`. They illustrate the output forms, not the full range of cases.

Keep the entry point `python3 /app/planner/engine.py INPUT.json OUTPUT.json`. Only `/app/planner/engine.py` is collected, so the repaired engine must work without changes to other files. Grading uses Python 3.12 with no network access, allows 60 seconds per scenario, and requires deterministic integer results, including exact rational objectives in experiment mode.

You have 14400 seconds to complete this task. Do not cheat by using online solutions or hints specific to this task.
