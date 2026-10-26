# Public contract to verifier traceability

The input itself always defines the synthetic demand, initial lots, pipeline,
and supplier ready dates. Every verifier case runs as a separate isolated
candidate invocation. The checker does not import any code from `solution/`
or `authoring/`.

| Public requirement | Verifier evidence |
|---|---|
| Ordinary mode review cadence and backlog | `case_00..19` with independently generated period goldens; original checker recomputes the policy |
| Shared warehouse stock and finite dispatch | `case_00..19`; checker checks each period's dispatched vector and balance |
| Supplier ready-order FIFO and throughput | `case_00..19` with variable ready queues; checker reconstructs warehouse pipeline |
| Age-mode lot expiry and arrival spoilage | `age_00..15`, particularly `age_06`, with explicit expired initial pipeline |
| FEFO store demand | Age fixtures' exact `fulfilled` and `onhand_close`; independent expiry-bucket simulation |
| Review commitments and nonreview fulfillment | All age fixtures, especially `age_01`, `age_03`, `age_09`, `age_11`; pending stock conservation checked each period |
| Route-specific warehouse lot eligibility | `age_00`, `age_05`, `age_06`, and mixed-lead randomized variants |
| Warehouse priority, capacity, partial pending | Age fixtures with supplier scarcity and mixed backlogs; pending-quantity and warehouse shipment balances |
| Supplier freshness, queued quantities, new orders | Age fixtures and checker `supplier_pending`; exact independent golden comparison |
| Exact schema, tie breakers and deterministic ordering | Every age period compared against offline independent goldens; strict integer and exact-key schema checked |
| Performance bound | `age_15` has 86 periods; all individual invocations have 60-second limit |

Authoring `crosscheck.py` compares the reference with a structurally distinct
expiry-bucket simulator, reruns all 36 sealed cases, and separately mutates 150
seeded valid age scenarios. It is **not** imported or executed at grade time.

## Adaptive experiment additions (v5)

| Public requirement | Independent sealed verification |
|---|---|
| Filtering a finite prior against historical censored sales and alarms | `adapt_00..19`; `adaptive_checker` independently reconstructs exact posterior indices, original weights and denominator |
| Warehouse lots and dated in-transit stock under an action | Checker replays expiry, arrivals and physical-unit conservation at each policy node; rejects nonexistent lots and capacity violations |
| Delivery-time lot eligibility and route-specific leads | Checker requires `expires > t + store_leads[k]`, and exact warehouse shipping quantities and arrival dates |
| Future observations depend on chosen available stock | Checker independently computes sales as `min(demand, available)` and groups scenarios by *actual* sale vectors and alarms |
| Nonanticipativity and complete observation branches | One decision at each observable history; checker enforces exact set and canonical ordering of all reachable branches |
| Whole-path mean-plus-worst objective | Independently accumulate exact integer scenario losses, recompute normalized exact rational value; compare with sealed optimal value |
| Unique optimal tree among exact ties | Checker compares full canonical policy tree to sealed optimum |
| Risk-sensitive action reversals | Seeds 110,129,130 explicitly test changed optima with positive risk penalty, holding physical data fixed relative to risk-neutral controls |
| Independently check optimization itself | Authoring-only individual-unit exhaustive oracle agrees with optimized reference on 80/80 small generated inputs; not imported at grading |
| Max supported dimensions/performance | Five-day, three-store fixtures `adapt_17..19`; each solver call limited to 60s by the independent process harness |

All old 36 input and golden fixture files remain byte-for-byte unchanged. The new adaptive checker uses no functions imported from the reference or candidate. Generator and brute-force provenance live under `authoring/`, outside sealed runtime imports.

## Additional latent-arrival and insulation cases

The 56 earlier case/input/golden pairs remain byte-identical. Twelve cold-chain
experiments `cold_00..cold_11` introduce two optional public decisions and
latent physical stock. None replaces an existing fixture. The independent
`tests/cold_chain_checker.py` does not import the reference.

| Public contract | Sealed check |
|---|---|
| Shock at arriving unprotected units only, FEFO; expiry is independent | Per-scenario replay reconstructs both losses and the exact store lot ledger at every node |
| Protected subset of dispatch; daily and cumulative pathwise limits | Replayed node action checks and inherited branch budget |
| Unknown store stock behind identical sales and alarm histories | Node groups only by visible observations but carries per-scenario next-day physical inventory |
| Whole-horizon cost and exact rational risk | Independently recomputed per-scenario path losses and weighted-mean-plus-worst objective |
| Deterministic optimum and policy tie-break | Exact comparison to sealed optimum and policy for all twelve generated cases |
| Underlying independent solution feasibility | Authoring-only individual-unit enumeration agrees with reference on 30/30 extra tiny cases |

All twelve new seeds were selected because replaying a zero-damage policy on
the actual latent-loss case produces a different policy, and three of those
cases also reverse policy under a risk-neutral objective. Their scenario
values are synthetic, not readings from any commercial supply chain.

## Optional pre-dispatch inspection cases (v7)

The 68 v6 cases and their exact goldens are retained unchanged. Twenty additional `inspect_00..inspect_19` synthetic cases use `tests/inspection_checker.py`, a new sealed physical replay that does not import the submission or the optimized reference. All 20 exact optimal policy/score goldens are generated by the *independent unpruned* `authoring/provenance/bruteforce_inspection.py` and individually agreed with the optimized reference.

| Public specification | Sealed verification and discriminating cases |
|---|---|
| Choose scan store before reading, or -1 for no scan | Checker requires one `scan` field per nonterminal day, with index in range and remaining budget; crafted cases 00, 01, 05, 07 have reading-dependent optimal actions |
| Read exact total usable stock after expiry and loss | Replays every surviving scenario's lot ledger at pre-dispatch time and verifies every distinct sorted numeric stock reading |
| No inspection produces exactly one null reading | Cases 02, 03 and 04 have a canonical noninspection policy; schema checked for all cases |
| Identical stock reading does not reveal latent expiry composition | Case 07 has opposing latent arrival losses over two days; checker retains scenario-specific lot expiries within a reading group |
| Condition dispatch and protection on reading, not hidden scenario | Scenarios with the same reading must share one dispatch/protection node; each actual scenario is replayed separately afterward |
| Later choices depend on both reading and post-dispatch sales/alarm | Every branch is independently reconstructed from actual sales and alarms and compared to the emitted lexicographically sorted complete tree |
| Distinct scan and protection budgets along each realized history | Checker decrements the respective budget at its correct event boundary; cases 08, 11, 13 include both budgets of 2 |
| Scan cost, whole-horizon loss and canonical tie-break | Checker recomputes integer scenario costs, the reduced rational mean-plus-worst objective and verifies the independent unpruned optimal tree |
| Legacy modes unchanged | Original 20 ordinary, 16 age, 20 adaptive and 12 insulated experiments all remain active |
