# Multi-echelon replenishment: perishable inventory under censored demand

The distribution network has a central warehouse and several retail sites.
The repair must retain two existing ledger modes and add adaptive shipment
experiments, including insulated-carrier loss and an optional pre-dispatch store inspection. The experiment is a genuine **inventory-control decision problem**:
its demand scenarios are not all distinguishable from historical sales, and
shipping today changes which information is available tomorrow. Expiring lots,
route-specific travel time and shared warehouse capacity restrict feasible
shipping decisions. The decision criterion combines posterior-average loss
with worst-scenario loss across the entire horizon, not one day's shortage.

The inputs are deterministic, **synthetic experiments**, not measurements from
any identifiable company or claims that the resulting policy is optimal for a
real network. The model is a deliberately finite laboratory for studying
information, spoilage and risk in a controlled multi-echelon setting.
`/app/SPEC.md` defines the public input/output contract; the three public
examples illustrate the two ledger schemas and the policy-tree schema.

## Difficulty

The unchanged original ledgers remain a regression obligation. In addition,
the candidate must recover a posterior from stockout-censored observations,
represent adaptive decisions that respect observable information, and optimize
a global mean-plus-worst loss over multiple feasible counterfactual demand
paths. Warehouse lot expiry and store-specific lead times constrain every
node of the policy tree. The action controls how much future demand will be observed, so choosing a fixed allocation independently for each
scenario is invalid. Maximizing short-term service is also not sufficient:
a path with low mean cost may have unacceptable worst-case exposure, and that
worst case can occur in a different observation branch from the mean-optimal
path. The model's finite support makes a legitimate exact solution possible,
but a solver has to handle this interaction rather than transcribe a stated
replenishment formula.

The intended worker is experienced in stochastic inventory control,
partially observed decision models and exact discrete optimization, as well
as event-ledger debugging. The expert-time estimate is **8–12 hours**, a
planning estimate rather than an observed human solve time. Size and timeouts
are not intended to be the primary source of difficulty. A feasible expert
solution explores joint physical and information states and retains enough
information to compare nonseparable whole-path risk before selecting a policy.

## Reference solution

The reference keeps the original two simulations for regression and provides
an exact finite-scenario experiment solver. It preserves uncertainty when
multiple latent paths yield identical censored sales, enumerates feasible
lot-identified shipments and reconstructs the common decisions in each
observation class. Because worst-case loss couples later branches, the solver
retains nondominated scenario-cost vectors until it can evaluate the complete
root objective. A canonical policy-tree tie rule gives a unique output. A
second authoring-only solver works at the **individual-unit** level and
exhaustively enumerates small cases without that dominance reduction.

## Verification

The isolated verifier runs the collected `/app/planner/engine.py` as an
unprivileged subprocess. The old 36 sealed trajectories remain unchanged.
Twenty original experiments test posterior censoring, indistinguishable
scenarios, information-dependent branches, expiry at transit boundaries,
scarce capacity, conditional routes, and reversals under the risk penalty.
Additional insulated-carrier cases test delayed, latent transport loss,
pathwise protection limits, and distinct inventories inside one observable
history. The original 56 cases are left byte-for-byte unchanged.
Every submitted experiment policy is independently replayed against **all
surviving demand scenarios** to validate causal information, conservation,
shipment eligibility, exact integer scenario losses and the exact rational
objective. Its objective and canonical policy then have to match sealed
optimal evidence. The checker neither imports the candidate nor the
reference algorithm. The authoring-only individual-unit exhaustive oracle is
crosschecked against the optimized solver on small generated instances.

All 98 tests have binary reward: every case must pass for `1`, otherwise `0`. Twenty pre-dispatch inspection experiments and ten destructive batch-assay experiments are in addition to the older regression cases. The batch-assay verifier independently replays destructive sampling, batch-aware dispatch, protection, sales/alarm branching, and whole-horizon risk before comparing with sealed canonical optima.
`tests/test.sh` emits CTRF under the separate verifier image. The authoring
code is not imported during grading; provenance scripts remain under
`authoring/provenance/`, not under `tests/`.

The new extension has a separate decision burden. A finite protection budget
must be allocated before unknown transit damage is realized. Since loss at
arrival is latent, two scenarios can produce identical sales yet enter the
next decision with different usable inventories. The reference and independent
checker therefore carry a vector of physical states per observed history,
not a single representative ledger. Protecting stock may increase today's
shipping cost while preserving tomorrow's chance of learning from sales.

The optional sensor study adds a second information event inside each day. The controller commits to an inspection before learning the stock quantity, but may condition shipments on the reading. A reading reveals only total usable stock, not its expiry profile, so scenario-indexed physical inventories remain necessary even after inspection. The scan budget is separate from the insulation budget. These are synthetic finite-horizon experiments; they do not establish empirical sensor effectiveness.

## Scientific grounding and limits

The modelling issues are drawn from peer-reviewed work on perishable
inventory with unobserved lost sales, finite-period demand learning and
multi-echelon shelf-life/lead-time trade-offs. The finite latent-scenario
posterior is an explicit **modelling choice** here: it isolates the effects
of censoring and nonanticipative policy construction without requiring
noisy continuous-parameter estimation. A mean-plus-worst loss functional is
an explicit, reproducible robustness choice, not a universal practical
recommendation. The deliberately finite support does not constitute a new
statistical inference theorem or empirical validation. Its scientific
content lies in solving the combined, decision-dependent inventory experiment
correctly under the stated assumptions. Originality is claimed for the
**particular coupled repair contract**, not for POMDPs, Bayesian filtering,
or perishable inventory as standalone textbook topics.

Research pointers with bibliographic details and the modelling boundary are
in `authoring/provenance/sources.md`.


## Destructive batch-assay calibration extension

The latest calibration adds a warehouse-batch assay mode because low-effort agents were still able to rebuild the earlier finite-scenario policy engine from the public contract. Warehouse lots now carry a decision-relevant batch identity that cannot be collapsed merely because two lots have the same expiry. An assay choice is shared before its reading, consumes one unit from the selected batch, then splits the information state by a scenario-dependent grade before dispatch. This couples identity preservation, destructive information gathering, nonanticipativity, expiry, protection budgets and global risk in one state transition. The ten sealed cases deliberately include same-expiry batches and grade collisions so an implementation that merges lots by expiry, conditions the assay on its unseen grade, or optimizes each grade/scenario independently produces plausible but incorrect policies.
