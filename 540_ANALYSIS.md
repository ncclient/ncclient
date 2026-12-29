# #540 ("Make the module more pythonic"): does it start a good path to a stable 1.0 API?

Assessed 2026-12-28 against `master` @ `5d0b2d9` (after #693). PR #540: VahidTa, opened 2022-06-22, one file
(`ncclient/manager.py`, +192/−0), still mergeable.

## Verdict

**No.** The goal is right: an explicit, discoverable `Manager` operation surface fits the 1.0 public-API work.
The mechanism is wrong:

- **It silently changes behaviour for Junos and SR OS users.** That breaks the backwards-compatibility rule.
- **It doesn't deliver what it claims.** Every new method is `(*args, **kwargs)`, so IDEs and `help()` learn
  nothing about the parameters. This is the maintainer's 2022 review point, and it still holds.

Recommendation: close #540 with thanks, and do the goal properly as described under "A better path".

## What the PR does

It adds 19 concrete `Manager` methods (`get`, `get_config`, `edit_config`, `commit`, `rpc`, …), one per
`OPERATIONS` entry. Each is `return self.execute(operations.<Class>, *args, **kwargs)`, with a docstring copied
from the operation class. `OPERATIONS` and `Manager.__getattr__` are left in place.

## Findings

### 1. It bypasses vendor operation overrides (breaking)

`Manager.__getattr__` only runs when normal attribute lookup fails. It checks the device handler's
`add_additional_operations()` **before** `OPERATIONS`, which is how vendors replace base operations. A concrete
method on the class wins over `__getattr__`, so the vendor override is never reached.

Two in-tree handlers override base operation names:

| Handler | Name | Vendor class (today) | Class with #540's methods |
|---|---|---|---|
| junos | `commit` | `juniper.rpc.Commit(confirmed, timeout, comment, synchronize, at_time, check)` | `edit.Commit(confirmed, timeout, persist, persist_id)` |
| junos | `rpc` | `juniper.rpc.ExecuteRpc(rpc, filter_xml)` | `rpc.GenericRPC(rpc_command, source, filter, config, target, format)` |
| sros | `commit` | `sros.rpc.Commit(confirmed, timeout, persist, persist_id, comment)` | `edit.Commit(...)` |

I checked this on the current `Manager` with a subclass that has methods of exactly #540's shape. I didn't run
the PR's own code, because auto mode blocked fetching and running it. Python's attribute lookup makes the
result the same either way:

```
Manager    junos  ['third_party.juniper.rpc.Commit', 'third_party.juniper.rpc.ExecuteRpc']
Manager    sros   ['third_party.sros.rpc.Commit']
LikePR540  junos  ['edit.Commit', 'rpc.GenericRPC']
LikePR540  sros   ['edit.Commit']
```

What this means for users:
- On Junos, `m.commit(comment=...)`, `at_time=`, `check=` and `synchronize=` would raise `TypeError`.
- On SR OS, `m.commit(comment=...)` would raise `TypeError` too.
- On Junos, `m.rpc(..., filter_xml=...)` would raise `TypeError`.
- On Junos, plain `m.rpc(elem)` would quietly switch from `ExecuteRpc` to `GenericRPC`.

Junos is ncclient's largest downstream user (PyEZ). The PR's claim that "all test_manager.py tests are passed"
is true only because no test checks that vendor overrides take precedence.

### 2. It weakens a documented extension point

The `manager.py` module docstring says `OPERATIONS` can be modified to extend the `Manager` API.
- **Adding** new keys still works with #540.
- **Replacing** an existing key, e.g. `OPERATIONS['get'] = MyGet`, would silently stop working, because the
  hard-coded method references `operations.Get` directly.

This follows from the same lookup rule as finding 1; I inferred it rather than testing it.

### 3. No signature value

`(*args, **kwargs)` gives IDEs, `inspect.signature` and type checkers nothing. The only gain is a docstring for
`help(m.get)`, and the Sphinx docs already provide that by hand-listing each method with its signature in
`manager.rst`.

### 4. It adds duplicated text that will drift

There are 19 copied docstrings, which now have to be maintained in two places. Some were already off when the
PR was written:
- `cancel_commit` documents `persist-id`, but the parameter is `persist_id`.
- The new module-docstring note refers to a `__getitem__` method that doesn't exist; it means `__getattr__`.

### 5. It doesn't touch the parts of the `Manager` API that matter for 1.0

- **The catch-all `__getattr__`.** Any unknown attribute becomes an RPC: `hasattr(m, "anything")` is `True`,
  and a misspelled `m.get_confg()` sends `<get-confg/>` to the device. Whether that is public API is a real
  1.0 question.
- **Vendor operations.** They are dynamic per device handler, so no fixed set of class methods can describe
  them correctly. Junos's `commit` takes different parameters from the base `commit`.

## A better path (non-breaking, fits the 0.9 plan)

1. **Lock in vendor precedence first (0.9, test-only).**
   - Add tests asserting that `m.commit` and `m.rpc` on junos, and `m.commit` on sros, dispatch to the vendor
     classes.
   - This turns finding 1 into a CI failure for any future #540-style change.
   - It belongs in `test/unit/test_public_api.py`, next to the `OPERATIONS` and `request()` signature snapshot
     that #693 already added. That snapshot already does the "make the surface explicit and stable" part of
     #540's goal.
2. **Discoverability without a second dispatch path (1.x, additive).**
   - Add `Manager.__dir__`, returning the normal attributes plus `OPERATIONS` keys plus this handler's vendor
     operations. REPLs, Jupyter and runtime completion then list operations correctly per device.
   - If explicit methods are still wanted, each must resolve the same way `__getattr__` does: vendor first, then
     `OPERATIONS`. Implement that once, e.g. in `_resolve(name)`, and have both `__getattr__` and any explicit
     methods call it.
3. **Signatures for static tooling (1.x, optional).**
   - Option: a `manager.pyi` stub with real keyword signatures, taken from the base `request()` signatures
     (which are now snapshot-tested, so they can't drift silently).
   - The catch: for the operations vendors override (`commit`, `rpc`), any static signature is wrong for some
     handler. The stub would need `**kwargs` there, or it would flag legitimate Junos calls.
   - This is worth doing only if users ask for typing. It isn't a 1.0 blocker.
4. **Docs from the source of truth (0.9, `PREPARE_FOR_1_0_0.md` §1.7).**
   - Generate the `Manager` operation list in `manager.rst` from the operation classes' `request()`
     docstrings, instead of hand-listing them or copying them into `Manager`.
   - Add a section on vendor overrides, which today appear only in code.
5. **DECISION for 1.0: the catch-all `__getattr__` RPC fallback.** Either:
   - keep it and document it as public ("unknown attribute names are sent as RPCs"), which is compatible; or
   - deprecate it in 0.9 in favour of `m.rpc(...)` / `m.dispatch(...)`, and remove it in 1.0.

   Recommendation: keep it. Removing it would break code that silently depends on it, and `rpc()` already covers
   the explicit case. Write it down in `PUBLIC_API_DRAFT.md` §2.2 either way.

## Suggested updates to `PREPARE_FOR_1_0_0.md`

- §1.9: close #540, linking this analysis and the vendor-precedence tests.
- §1.2 or a new test item: vendor-precedence tests (path step 1).
- §1.7: generate the `Manager` operation docs from the operation classes, and document vendor overrides.
- "After 1.0": `Manager.__dir__`; an optional `.pyi` stub.
- Open decisions: the `__getattr__` RPC fallback (path step 5).
