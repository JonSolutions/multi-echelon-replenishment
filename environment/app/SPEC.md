# Multi-echelon stock ledger: public contract

There are two existing, deterministic ledger modes and an adaptive cold-chain
experiment. Ledger inputs require an exact integer state trajectory. An
experiment input instead requires an optimal shipment-policy tree using
stockout-censored historical sales and a finite weighted set of demand paths.
The synthetic data are controlled experiments, not measured company records.
All dates are integer periods starting at 0.

Run `python3 /app/planner/engine.py INPUT.json OUTPUT.json`. Ledger inputs
output `scenario_id` and `periods` (exactly `horizon` records). Both ledger modes
use a single warehouse, stores numbered `0..stores-1`, positive transport lead
times, persistent unmet customer demand, finite dispatch capacities, and FIFO
supplier orders. An order, a physical dispatch, and an arrival are different
events. The output must reflect their actual periods, including events that
occur on a day when the destination cannot submit a new order.

## Ledger-mode input

The required JSON fields are `scenario_id` (string), `horizon` (positive
integer), `stores` (positive integer), `supplier_lead` (positive integer),
`store_leads` (one positive integer per store), `S_wh` (warehouse base-stock
target), `S_store` (a base-stock target per store), `review_period` (positive
integers per store), `warehouse_capacity` and `supplier_capacity`
(nonnegative daily dispatch caps), `init_wh_onhand`, `init_store_onhand`
(nonnegative initial quantities), and `demand` (a nonnegative integer
`horizon × stores` matrix).

`init_pipeline` is an optional list of `{dest,arrive,qty}` shipments. `dest`
is `"wh"` or a zero-based store index. `init_supplier_queue` is an optional
list of `{ready,qty}` undispached purchase orders in their original insertion
order. A supplier queue record cannot ship before `ready`; supplier dispatches
are limited by `supplier_capacity`, oldest ready date first, then insertion
order. Shipped supplier stock arrives at `t + supplier_lead`. Positive lead
times ensure that a dispatch at `t` cannot arrive in the same period.

An opening balance is measured *after usable arrivals* in its period. At each
store, current demand is added to carried backlog; available stock serves the
oldest outstanding customer demand first. Unfilled demand remains in backlog.
Warehouse dispatches and supplier dispatches occur after store demand. Nothing
may be dispatched twice or counted as both awaiting dispatch and in transit.

## Ordinary-stock compatibility mode

Omitting `age_mode`, or setting it false, selects the ordinary-stock contract.
There is no product expiry. In a review period `t` (when
`t % review_period[k] == 0`), store `k` requests

`max(0, S_store[k] - (onhand + future_in_transit - backorder))`.

`future_in_transit` includes only store-bound shipments arriving *after* `t`.
On other dates the new request is zero. Requests in this mode apply only to the
same day's allocation. Rank stores by larger backorder, then larger computed
shortage, then smaller index. In that order, each receives at most its request,
remaining warehouse stock, and remaining daily warehouse capacity. Each
shipment arrives after the destination's store lead time. The warehouse places
a new supplier order after those dispatches, targeting `S_wh` using remaining
on-hand stock plus warehouse-bound shipments arriving strictly after `t`.
Undispached supplier orders do not enter this compatibility-mode inventory
position, but remain in the FIFO supplier queue until capacity becomes
available. Supplier dispatches occur after the new order is appended.

Ordinary-stock period output is `{t,warehouse,stores}`. `warehouse` has
`onhand_open`, `arrivals`, `shipped_out` (a vector in store-index order),
`ordered` (new supplier order), and `onhand_close`. Each store has
`onhand_open`, `arrivals`, `demand`, `fulfilled`, `backorder`, `ordered` (new
request, not shipment), and `onhand_close`. All entries are integer quantities.
In ordinary mode only, optional extra top-level summary fields are ignored
by the verifier. The expected result for `/app/data/example.json` documents
this mode's schema.

## Shelf-limited mode

`age_mode: true` enables dated lots and open store commitments. In this mode,
`shelf_life` (a positive integer), `init_wh_lots` (lot records), and
`init_store_lots` (an array of lot-record arrays, one per store) are required.
Each lot is `{expires,qty}`. The initial lot quantities sum exactly to the
corresponding `init_*_onhand` field. Each `init_pipeline` record also carries an
`expires` integer. Lot identities need not be emitted; expiry dates distinguish
all units relevant to the policy. A unit with expiry `e` is usable at period
`t` exactly when `e > t`. A unit expiring at the moment of receipt is spoiled
in transit. At the start of each period, before accepting incoming shipments,
all units with `expires <= t` leave on-hand stock. Expired inbound units never
enter that period's usable arrivals. Both types of loss count as `expired` at
their destination. No supplier stock ages before dispatch: new warehouse-bound
supplier shipments receive `expires = arrival_period + shelf_life`.

Store demand consumes the earliest-expiring usable units first. Review orders
represent *new commitments* rather than all stock immediately shipped. The
warehouse can fulfill an older commitment on a date when the store does not
review. A store's pending commitments persist until physically dispatched, and
partial dispatches consume the oldest commitment first. At a review date,
let `a = t + store_leads[k]`. The store's forward-looking position is

`usable_stock_at_a + qualified_pipeline_at_a + pending_commitments - backorder`.

Here `usable_stock_at_a` is today's store on-hand with `expires > a`.
`qualified_pipeline_at_a` is the sum of store-bound shipments whose arrival
is strictly after `t` and whose expiry is later than both arrival and `a`.
The new commitment is `max(0, S_store[k] - position)`; on nonreview dates it is
zero. Its shortage for today's dispatch-priority tie break equals this new
commitment (zero on nonreview dates).

Warehouse dispatch considers every store with a pending commitment. Priority
is oldest pending-commitment creation period first; ties use larger *current*
customer backorder, larger *today's* shortage, and smaller store index. Within
a store, committed units are fulfilled FIFO by creation date. At most
`warehouse_capacity` total units depart in a period. Stock assigned to a
store must remain usable on that store's scheduled arrival date:
`expires > t + store_leads[k]`. Among eligible warehouse lots use earliest
expiry first. A high-priority store with no compatible lot does not prevent a
lower-priority store from receiving shorter-lead-compatible stock. Unused
warehouse stock stays on hand and remains subject to future expiration.

After store dispatch, the age-tracked warehouse forms its new supplier order
against `S_wh`. Its inventory position includes its remaining lots with
`expires > t + supplier_lead`, future usable warehouse-bound shipments
(`arrival > t` and `expires > arrival`), and all *not-yet-dispatched* supplier
orders. Append the new order with `ready=t`, then use the same supplier FIFO
rule and daily capacity as above. Supplier lots are fresh at warehouse
arrival, not at the original order's creation date.

Age-tracked output has exactly the top-level `scenario_id` and `periods`
fields. Age-tracked period records retain the ordinary fields and additionally report
`warehouse.expired`, `warehouse.pending_store_orders` (K-vector of commitments
still awaiting physical dispatch at period end), `warehouse.supplier_pending`
(total supplier-queued quantity at period end), and `stores[k].expired` and
`stores[k].pending` (its pending commitment quantity at period end).
`onhand_open` remains *after* on-hand expiry and usable arrivals. `arrivals`
excludes spoiled inbound lots. `shipped_out[k]` counts only units actually sent,
which therefore cease to be warehouse on hand immediately. `ordered` at either
echelon remains *new* orders created today, not old orders filled today.
All numeric fields, dates, counts, and balances must be JSON integers.
`/app/data/age_example.json` and its expected output provide a compact example
of the additional schema, but are not an exhaustive set of the valid states.

All ledger-mode inputs are deterministic. The required trajectory is unique
under the stated tie breakers.

## Adaptive cold-chain experiment

`experiment_mode: true` selects this contract instead of either ledger mode.
The problem here is **decision-making from censored observations**, not
replaying the fixed replenishment policy above. The warehouse must choose
shipments before it sees that day's demand. Its action changes what will be
learned from the sales record, and decisions on later days can depend only on
information already observed. A risk penalty couples total costs across
counterfactual demand paths. An output that dispatches each path's clairvoyant
optimum separately is not a feasible policy.

The required input contains `scenario_id`, `horizon` (1–5), `stores` (1–3),
`store_leads` (one positive period count per store),
`warehouse_capacity` (nonnegative daily shipping capacity),
`init_wh_lots` and `init_store_lots` (one array per store). Lots are
`{expires,qty}`, with positive quantity and integer expiry. `init_pipeline`
may supply `{dest,arrive,expires,qty}` shipments already in transit; `dest` is
`"wh"` or a store index. There are no discretionary supplier orders in this
experiment. Incoming warehouse supply is exactly the warehouse-bound
`init_pipeline`. Store and warehouse inventory and the entire scheduled
shipment pipeline are observable.

A lot with expiry `e` is usable on day `t` iff `e > t`. Each day, expire
on-hand lots with `e <= t`, then receive that day's scheduled shipments;
shipments with `expires <= t` are spoiled on arrival. Count all those units
as waste. The warehouse chooses dispatch quantities from its remaining lots,
with a total quantity not exceeding `warehouse_capacity`. A shipment from a
warehouse lot with expiry `e` to store `k` is admissible only when
`e > t + store_leads[k]`; it leaves the warehouse today and arrives on
`t + store_leads[k]`. Units in transit cannot be sold or dispatched again.
Current-day customer demand occurs after dispatch. Each store serves as much
as possible, consuming earliest-expiring lots first. The unsatisfied demand
is *lost*, not carried as a backorder. After sales, inventory remains for the
next period, possibly expiring on its next opening. Shipments scheduled beyond
`horizon - 1` have shipping costs but no within-horizon sales or salvage.

The decision-maker does not know the future demand path. The input's
`scenarios` is a nonempty list, in fixed index order. Each scenario supplies
positive integer `weight`, `past_demand` (one historical K-vector per observed
history row), `past_alarm` (one integer per history row), `demand` (a
`horizon × stores` nonnegative integer matrix), and `alarm` (one integer per
future day). Demand and alarms are scenario-contingent. `history` contains
previous measurements `{available, sales, alarm}`. In those measurements the
observed sale for each store must equal `min(available, past_demand)`, and the
alarm must match the scenario's `past_alarm`. Discard scenarios inconsistent
with *any* historical measurement. The remaining scenarios retain their
original positive integer weights, with total `W`. At least one survives.
A stockout sale does not identify the latent lost demand above availability.

For a future day, the only new information revealed **after that day's
shipment and sales** is the K-vector of observed sales and that day's alarm.
Scenarios with the same complete observation history must receive the same
shipment decisions. A branch can depend on past observed sales and alarms,
never on the true future path or unobservable lost sales. Branch labels sort
by `(sales tuple, alarm)` in ascending lexicographic order. All branch labels
must be attainable for at least one surviving scenario given the chosen
shipment policy; none may be missing. At the end of the horizon emit the leaf
`{"end":true}`. Inventory and the shipment pipeline carry across branches in
accordance with observed physical events.

`lost_cost` and `ship_cost` are nonnegative K-vectors;
`holding_cost`, `waste_cost`, and `risk_weight` are nonnegative integers. The
integer cost charged to scenario `i` on day `t` is the sum of:

* `lost_cost[k] * (demand[t][k] - sales[t][k])` across stores;
* `ship_cost[k] * dispatched_qty[k]` across stores;
* `holding_cost` times warehouse and store on-hand units **after sales**;
* `waste_cost` times all units spoiled that day, including spoiled arrivals.

Let `L_i` be the whole-horizon cost of scenario `i` under the *same adaptive
policy*. Among all feasible policies, minimize exactly

`J = (sum_i weight_i * L_i) / W + risk_weight * max_i L_i`.

The maximum spans the surviving scenarios, not just one terminal observation
branch. This global tail term must be evaluated on each entire scenario
history. No rounding is permitted. With equal objectives, choose the policy
whose canonical JSON text (`json.dumps(policy, sort_keys=True,
separators=(',',':'))`) is lexicographically smallest. The policy text
includes all reachable observation branches and terminal leaves.

Experiment output has **exactly** these five top-level keys:

```
{
  "scenario_id": "experiment_id",
  "posterior": {"indices": [0], "weights": [2], "denominator": 2},
  "objective": [12, 1],
  "scenario_costs": [12],
  "policy": {
    "dispatch": [[0, 4, 2]],
    "branches": [
      {"sales": [1], "alarm": 0, "node": {"end": true}}
    ]
  }
}
```

This object illustrates the **shape** only. Its numbers are not a runnable
input/output pair. `posterior.indices` are the retained zero-based original
scenario positions, increasing; `posterior.weights` are their unreduced
original integer weights in that order; `posterior.denominator` is their sum.
`scenario_costs` has one integer in that same order. `objective` is the exact
`[numerator, denominator]` pair in lowest positive-denominator terms.
`policy.dispatch` is a list of `[store_index, expiry, positive_qty]` triples,
sorted by store index then expiry, with no duplicate pair and no zero entry.
`policy.branches` is the sorted list of reachable observation branches.
Use the literal shape `{"end":true}` only at terminal leaves. Empty dispatch
lists and one-branch nodes are valid. No additional keys are permitted.

## Insulated-carrier extension (cold-chain experiments only)

When `experiment_mode` and `cold_chain_mode` are both true, the original
experiment rules above still apply, with the following additional physical
and decision requirements. The two fixed-ledger modes and experiment inputs
without `cold_chain_mode` are unchanged. The extra fields are mandatory in
this extension:

- `protection_budget`: a nonnegative integer maximum number of insulated
  dispatched units along **each complete realized history**, across all days.
- `protection_capacity`: a nonnegative per-day maximum of insulated units.
- `protection_cost`: a nonnegative cost per insulated unit, charged on dispatch.
- Each scenario additionally supplies `arrival_loss`, a nonnegative integer
  `horizon × stores` array. These are latent transport-loss quantities, not
  observations or fields that the decision-maker may inspect.

For this extension, `horizon` is 1–3, `stores` is 1–2, there are at most three
scenarios, `warehouse_capacity` is at most 2, `protection_budget` and
`protection_capacity` are at most 2, and at most four warehouse-bound units
are available in total from initial warehouse stock and incoming warehouse
shipments. These finite limits describe the laboratory's small policy-tree
cases; no limit changes for other modes.

Shipments already in `init_pipeline` are unprotected. Ordinary shipments
continue to use the original transit and expiry rules. During a period's
arrivals, after normal expiry and before customer demand, a scenario's
`arrival_loss[t][k]` destroys up to that many *unprotected, usable units
arriving at store k that day*. Destroy the earliest-expiring newly arrived
unprotected units first. If fewer susceptible units arrive, the surplus
shock has no effect. Insulated arrivals and inventory already on a store's
shelf are not damaged by this shock. Damage counts as waste under
`waste_cost`. Expired insulated stock remains subject to ordinary expiry.
Warehouse-bound shipments are unaffected by transport loss.

Store-side transit damage is not separately reported during the experiment.
The controller knows its shipment decisions and scheduled arrival dates, but
cannot directly observe the quantity spoiled in transit or the resulting
true store inventory. The only newly observed information remains that day's
sales vector and public alarm. Consequently, two demand scenarios can give
identical observed histories while carrying *different store inventories*.
Future actions in such scenarios must still be identical until a later
observable sales/alarm difference separates them. Warehouse inventory and
committed shipment quantities remain known and common within a history.

A cold-chain policy's nonterminal node has **exactly** `dispatch`, `protect`,
and `branches`. Its `dispatch` is the same sorted list of `[store,expiry,qty]`
triples as in the original experiment. `protect` is another sorted list of
`[store,expiry,qty]` triples with strictly positive integer quantities and
unique `(store,expiry)` pairs. Each protected triple must be a subset of the
same node's dispatched quantity for that pair. The sum of protected units
must not exceed `protection_capacity` that day nor the remaining
`protection_budget` along the history; unused budget can be carried into
later periods. The remaining budget is known from previous actions and is
shared by scenarios within one observable history. `protect: []` is valid.
A policy cannot protect preexisting pipeline stock retroactively.

The scenario's daily cost additionally includes `protection_cost` times the
number of insulated units dispatched that day. All other costs, posterior
filtering, loss aggregation, branch ordering, canonical JSON tie-breaking,
exact rational objective, and terminal leaf shape are unchanged. The emitted
policy and reported scenario costs are checked across every surviving latent
physical state, not just one representative inventory per observation class.

For example, a cold-chain node with a single protected unit may start
`{"dispatch": [[0,5,1]], "protect": [[0,5,1]], "branches": [...]}`.
The ellipsis here abbreviates the actual observation branches; complete
output must include every reachable branch and its exact child policy.

The public experiment is `/app/data/experiment_example.json`, with its
corresponding `_expected.json`. It is a diagnostic example, not the complete
set of valid information and resource states. The evaluator verifies both
feasibility under every surviving scenario and globally optimal value, not
merely consistency of the reported costs. The optimization problem is
finite and deterministic for every valid input. No online data are needed.

## Optional pre-dispatch inspection experiment

Setting `experiment_mode: true`, `cold_chain_mode: true`, and
`inspection_mode: true` enables a single-store inspection before each day's
shipment decision. All insulated-carrier rules above remain in force, except
for the nonterminal policy-node shape and the additional observations and
costs defined here. Neither the ordinary and shelf-limited ledgers nor the
original two experiment variants change.

The input additionally requires `scan_budget` and `scan_cost`, both
nonnegative integers. `scan_budget` is the maximum number of inspection
operations along each complete realized history, counting earlier days.
There is at most one inspection per day. This variant uses the existing
insulated-carrier bounds (horizon 1–3, 1–2 stores, at most three scenarios,
warehouse dispatch capacity at most 2, and at most four warehouse-bound
units in total) with `scan_budget <= 2`. Scans do not consume insulated
capacity or the separate `protection_budget`.

Every day first expires on-hand stock, receives scheduled shipments and
applies the scenario's unobserved `arrival_loss`, exactly as in the
insulated-carrier extension. At that point, **before choosing warehouse
shipments**, the controller may choose to inspect one store, receiving its
exact *total usable on-hand quantity* after expiry and today's transit
damage. The reading does not reveal the store's lot expiry composition,
latent demand, future damage, or any other store's inventory. It is
available immediately for that day's dispatch and protection decisions.
Choosing no inspection reveals no new information. The controller must
choose which store to inspect (or no inspection) using only information
previously observed; the store choice cannot depend on the reading it is
about to receive. Dispatch and protection may then depend on that reading.
Current-day demand and the public alarm are observed **after dispatch** as
before. Both inspection readings and subsequent sales/alarm observations
remain part of the controller's observable history on future days. Even
when a reading is the same for two scenarios, their underlying expiry
composition may differ, and their subsequent dispatch must remain shared
until another allowed observation separates them.

Every nonterminal inspection-policy node has exactly the fields `scan` and
`readings`. `scan` is `-1` for no inspection, or the chosen store index.
If the remaining scan budget is zero, it must be `-1`. The `readings` array
has exactly one entry for each distinct attainable reading across the
surviving scenarios. Entries are sorted by the numeric `stock` value.
When `scan` is `-1`, the array contains **one** entry with `stock: null`.
Each reading entry has exactly `stock`, `dispatch`, `protect`, and
`branches`. The last three have precisely their previous insulated-carrier
semantics and constraints, evaluated within the scenarios yielding that
reading. The `branches` list contains every attainable post-dispatch
`(sales, alarm)` observation in its original lexicographic order; a child
is the next day's inspection-policy node. Terminal leaves are still
exactly `{"end":true}`.

An inspection costs `scan_cost` on its day **in every scenario that reaches
the node**, whether the reading is useful or not. This is in addition to
shipping, protection, holding, waste and lost-sale costs. Unused scan
budget carries into later days. The posterior from historical observations,
full-horizon risk objective, exact reduced fraction, scenario-cost order
and canonical JSON tie-break are unchanged. Only whole policies that share
their inspection choices before the reading and their dispatch decisions
within each reading are feasible.

For shape only, one possible nonterminal node is
`{"scan":-1,"readings":[{"stock":null,"dispatch":[],"protect":[],
"branches":[{"sales":[0],"alarm":0,"node":{"end":true}}]}]}`.
The arrays of observations must describe the actual surviving scenarios,
not the example's placeholder values. All input observations and hidden
paths are seeded synthetic data. Ground-truth values come from a separate
finite policy-tree enumerator rather than from submitted output.

## Optional destructive warehouse-batch assay experiment

Setting `experiment_mode: true`, `cold_chain_mode: true`, and
`batch_assay_mode: true` selects a warehouse-batch information experiment.
This mode is separate from `inspection_mode`; a valid input never enables both.
All insulated-carrier timing, censored sales, public alarms, scenario filtering,
whole-horizon risk aggregation, protection rules, and terminal leaf rules still
apply unless this section replaces them.

This extension adds `assay_budget` and `assay_cost`, both nonnegative integers.
`assay_budget` is the maximum number of destructive warehouse-batch assays along
one realized history and is at most 2. The experiment bounds are horizon 1--3,
1--2 stores, at most four retained scenarios, warehouse dispatch capacity at
most 2, and at most five warehouse-bound units in total. Every initial
warehouse lot, and every warehouse-bound `init_pipeline` record, additionally
has a nonempty string `batch`. Batch strings are identifiers and must be
preserved even when two batches have the same expiry. Store lots do not need a
batch field. Store-bound initial pipeline records may omit `batch`.

Each scenario additionally contains `batch_grade`, an object mapping every
warehouse batch appearing in the input to a JSON integer. Grades are latent
until the corresponding batch is assayed. They are synthetic scenario data,
not probabilities or empirical measurements.

At the start of every period, ordinary expiry, warehouse/store arrivals and
scenario-specific unprotected store-arrival loss occur first. The controller
then chooses either no assay or one currently usable warehouse batch. This
assay choice is made from the information available before its reading and
therefore must be shared by all scenarios in the current information set. A
batch can be chosen only if at least one usable unit from that batch is on hand
and the remaining `assay_budget` is positive.

An assay is destructive. Before the grade is revealed, remove exactly one unit
from the selected batch, choosing that batch's earliest-expiring usable
warehouse lot. The sampled unit leaves inventory permanently but is not counted
as ordinary expiry or transit waste. The scenario's integer `batch_grade` for
the selected batch is then revealed immediately. The controller may condition
that day's dispatch and protection decision on the grade. Choosing no assay
reveals no grade and removes no unit. Every performed assay adds `assay_cost`
to the cost of every scenario reaching that assay choice. Unused assay budget
carries forward.

Warehouse batch identity remains decision-relevant after the reading. Dispatch
records in this mode are `[store_index,batch,expiry,positive_qty]`. Protection
records have the same four-field shape and identify a protected subset of the
corresponding dispatch record. Records are sorted by store index, then batch
string, then expiry; duplicate `(store,batch,expiry)` records and zero
quantities are forbidden. A dispatch can use only on-hand stock of that exact
batch and expiry. Once a unit leaves the warehouse its batch identity has no
further physical effect: store transit loss, protection, expiry, sales and
holding are exactly the insulated-carrier rules. Thus batches that share an
expiry may become physically interchangeable after dispatch but are not
interchangeable while they remain assayable warehouse stock.

Every nonterminal policy node in this mode has exactly `assay` and `readings`.
`assay` is `-1` for no assay or the selected batch string. With no remaining
assay budget it must be `-1`. `readings` contains one entry for each distinct
grade attainable among the surviving scenarios, sorted by numeric grade. When
`assay` is `-1`, it contains exactly one entry with `grade: null`. Each reading
entry has exactly `grade`, `dispatch`, `protect`, and `branches`. Dispatch and
protection use the four-field batch-aware records above. `branches` contains
all reachable post-dispatch `(sales,alarm)` observations in lexicographic
order, and its child is the next day's batch-assay policy node. Terminal leaves
remain exactly `{"end":true}`.

Two information states that have the same total warehouse quantity and the
same expiry histogram are still different when the quantities belong to
different batches, because future assay choices and readings differ. Likewise,
two scenarios that produce the same assay grade remain coupled until a later
allowed observation separates them, even if their hidden store inventories or
future grades differ. A valid policy must preserve both forms of
nonanticipativity.

The posterior object, scenario-cost order, exact reduced rational objective,
canonical JSON tie-break, protection budgets, cost terms, and historical
scenario filtering are unchanged. The evaluator replays the emitted policy in
every surviving scenario and also compares it with a sealed globally optimal
canonical policy. No online data are needed.
