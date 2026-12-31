# Preparing ncclient 1.0.0: action plan

Status as of 2026-12-29: `v0.8.0` released; 0.9.0 work in progress on `master` (#693, #694).
Companion document: [`PUBLIC_API_DRAFT.md`](PUBLIC_API_DRAFT.md), which defines what 1.0 promises.

## Why 0.9.0 first

1.0 is a promise: the public API stays compatible across 1.x. ncclient already runs that way in practice
(backwards compatibility is maintained, and `pyproject.toml` declares `Production/Stable`), so 1.0 mostly writes
down what already happens. What 1.0 needs before it can be tagged:

- a defined public API (otherwise SemVer means nothing);
- docs that cover that API;
- one window to make the few breaking cleanups that would otherwise wait for 2.0.

The plan is therefore:

1. **0.9.0:** everything that's non-breaking: fixes, additions, docs, CI, policy, and a `DeprecationWarning` for
   everything 1.0 will remove or change. Users get at least one minor release of warnings.
2. **1.0.0rc1:** the breaking removals listed in Phase 2, nothing else.
3. **1.0.0:** after a soak on real devices.

Don't wait on asyncio (#225) or new protocols (#500, #538) for 1.0. They are additive and belong in 1.x; if
asyncio needs a different API, that's what 2.0 is for.

Work through the phases in order. Items marked **DECISION** need a maintainer call before the work starts.

---

## Phase 0: done

- [x] Public API defined in `PUBLIC_API_DRAFT.md` (tiers, rules, decisions A–G accepted).
- [x] #593: `NCElement` exposes `ok`, `error`, `errors`, `xml`, `data` (decision A), on `feat/public-api-0.9`.
- [x] `TransportPermissionError`, with `PermissionError` as a deprecated alias (decision B).
- [x] `DeprecationWarning` for positional `connect()` arguments after `host`/`port` (decision C).
- [x] libssh documented as provisional (decision E).
- [x] `operations.__all__` and `transport.__all__` completed; public-surface snapshot test
      `test/unit/test_public_api.py` (decision G).
- [x] `from ncclient.transport import *` no longer crashes on Windows.
- [x] Stray `V0.8.0` tag deleted; source builds work again.
- [x] Read the Docs: `stable` activated and made the default; serves 0.8.0.

---

## Phase 1: v0.9.0

### 1.1 Land the groundwork

- [x] Review and merge `feat/public-api-0.9` (#693).
- [x] Watch its CI on Windows in particular (the `transport.__all__` fix has only been tested on macOS).
      Windows 3.11–3.13 green on #693 and #694.

### 1.2 Additive API (no compatibility impact)

- [x] Add a read-only `Manager.device_handler` property. PyEZ reaches into `_conn._device_handler.transform_reply`.
- [x] Add `Manager.device_handler` and `Manager.session()` to the snapshot test.
- [ ] Ask downstream projects to move off private attributes. Asked 2026-12-31, pointing at `0.9.0rc4`; track
      these until they're closed:
  - PyEZ, [Juniper/py-junos-eznc#1441](https://github.com/Juniper/py-junos-eznc/issues/1441):
    `_conn._session` → `Manager.session()` (0.8.0), `_conn._device_handler` → `Manager.device_handler`,
    `._NCElement__doc` → `NCElement.root` (#732; PyEZ reads it on every `dev.rpc` call). Also asked: detect
    `filter_xml` by name, not by `ExecuteRpc.request` having exactly three parameters;
  - NAPALM, [napalm-automation/napalm#2362](https://github.com/napalm-automation/napalm/issues/2362): Junos
    driver `._NCElement__doc` → `NCElement.find()`, and `_session.transport` → `Manager.session().transport` in
    the Junos and IOS-XR NETCONF drivers;
  - Ansible `netcommon`,
    [ansible-collections/ansible.netcommon#845](https://github.com/ansible-collections/ansible.netcommon/issues/845):
    `manager._timeout` → `Manager.timeout`.
- [ ] Until PyEZ has moved, keep what it depends on: `_NCElement__doc` (pinned by a test), the `NCElement(result,
      transform_reply, huge_tree)` constructor, which it calls directly, and `ExecuteRpc.request`'s three
      parameters, since adding one would turn PyEZ's `filter_xml` off. All three are pinned in
      `test/unit/test_public_api.py` (`test_ncelement_private_doc_still_works`, `test_signatures_pyez_depends_on`).
- [x] Test that vendor operations take precedence (test-only): `m.commit` and `m.rpc` on junos, and `m.commit` on
      sros, must dispatch to the vendor classes, not `edit.Commit` / `GenericRPC`. Nothing checks this today, and
      it's what #540 would have broken. Put it in `test/unit/test_public_api.py`.
      `test_vendor_operations_take_precedence` pins those, plus any vendor operation that shadows a base one on
      every public device handler; a concrete `Manager.commit` makes it fail.
- [x] #711: YANG Push and subscribed notifications (RFC 8639/8641), superseding the CiscoDevNet fork (#500). The new
      API is provisional in 0.9.x, and the fork's pre-RFC dialect becomes an IOS XE vendor operation. Accepted
      breakage: `establish_subscription` and the other subscription method names stop reaching the catch-all RPC.
      Done in 0.9.0 (#712), tested against netopeer2 and IOS XE; the release note is tracked in 1.10.

### 1.3 Deprecations (warn in 0.9, remove in 1.0)

- [x] `Manager.scp()`: emit `DeprecationWarning`. It forwards to `Session.scp()`, which only raises
      `NotImplementedError`, so nobody can be using it successfully.
- [x] `CsrDeviceHandler` / `device_params={'name': 'csr'}`: already warns since 0.7.x; mention the 1.0 removal in
      the warning text and the release notes.
- [x] `ncclient.transport.errors.PermissionError`: no runtime warning is possible without breaking
      `import *` (see `PUBLIC_API_DRAFT.md` §2.4), so deprecate it in the docs and release notes.
      Docs done (`transport.rst`); the release note is tracked in 1.10.
- [x] Positional `connect()` arguments: done; the release note is tracked in 1.10.

### 1.4 Behaviour fixes

These change observable behaviour, so each needs a release note. All three fix hangs or noise that nobody can be
relying on deliberately.

- [x] **Unbounded hello wait.** `SSHSession.connect(timeout=None)` passes `None` to `_post_connect()`, so
      `init_event.wait(None)` (`transport/session.py:119`) blocks for ever if the server authenticates but never
      sends `<hello>`. Fall back to 60 s when `timeout is None`. Regression from the #550 fix.
- [x] **Unbounded close join.** `SSHSession.close()` loops `while is_alive(): join(10)` (`transport/ssh.py:167`),
      so #394's hang is still possible. Bound the total wait and log if the thread is still alive.
- [x] **#561:** add `logging.getLogger('ncclient').addHandler(logging.NullHandler())` in `ncclient/__init__.py`,
      so apps without logging configured stop getting paramiko errors on stderr.
- [x] **Unbounded libssh close join.** `LibSSHSession.close()` called `join()` with no timeout, the same hang as
      SSH's. Now bounded at 60 s with a warning; the channel stays with the session thread, since libssh isn't
      thread-safe.

### 1.5 Small bug fixes

- [x] libssh: missing quote in the unsupported-argument warning (`transport/libssh.py:136`).
- [x] libssh: stray `print(sock_fd)` in `connect()` (`transport/libssh.py:164`).
- [x] libssh: `connect()` leaks its TCP socket when it refuses a host key (raises `SSHUnknownHostError` without
      closing it).
      Fixing it exposed that libssh and ncclient both closed the same descriptor (libssh closes it when a connected
      session is freed), which could close an unrelated socket that had reused the number. libssh now gets a
      duplicate of its own.
- [x] Flaky `test_tls.py::TestTLS::test_close_tls`: `@patch('socket.socket.close')` patches every thread's
      sockets, so leftover threads from earlier tests count too. Patch `session._socket` instead.
      `test_unix_socket.py` has the same pattern.

### 1.6 Free cleanups (dead code, not API)

- [x] `ncclient/__init__.py`: remove the dead `__version__ = (0,6,12)` and the Python 3.5 check.
- [x] Remove the `selectors2` fallbacks (`transport/session.py`, `transport/parser.py`, `transport/ssh.py`) and the
      `urlparse` fallback (`operations/util.py`). `parser.py` and `ssh.py` never used `selectors`, so the import went.
- [x] Remove the `mock; python_version < '3.6'` test extra from `pyproject.toml` (and `requirements-test.txt`),
      and the `sys.version_info < (3, 6)` skip in `test_tls.py`. Left alone: 16 test files still have unreachable
      `from mock import` / `selectors2` import fallbacks, and the skipped `test_run_send_py2` patches `selectors2`.

### 1.7 Documentation (the bulk of 0.9)

- [x] Turn `PUBLIC_API_DRAFT.md` into a docs page ("API stability"), linked from `index.rst`.
      `docs/source/api_stability.rst`. `PUBLIC_API_DRAFT.md` stays as the record of decisions A–G, with a header
      pointing at the page.
- [x] Write a versioning policy (it can live on the same page):
  - SemVer, and what "public" means (point at the tiers);
  - deprecation window: at least one minor release with a `DeprecationWarning` before removal;
  - Python support policy (`>=3.11` from 0.9.0; see 1.8);
  - where release notes live (GitHub releases).

  Then close #417 with a link to it. Policy written (same page, including the 0.9 deprecations table); close
  #417 once it's live on Read the Docs.
- [x] Document the missing entry points in `manager.rst`: `connect_tls`, `connect_uds`, `connect_libssh`,
      `connect_ioproc`, `call_home`, and `use_libssh=True`. Each got a real docstring (most had none or one
      line), and `connect` is documented as a function. `index.rst` gained the missing `sros` and `ericsson`
      handlers.
- [x] **Bug found while documenting:** `manager.connect()` dispatches only `if "host" in kwds`, so
      `connect("router", ...)` with a positional host returns `None` silently. Fixed in #715: *host* is taken
      from the first positional argument when not passed by keyword, and dispatched as for `host=`; with no
      host at all, `connect()` raises `TypeError`. The release note is tracked in 1.10.
- [x] Document `TLSSession`, `UnixSocketSession` and `LibSSHSession` (marked provisional) in `transport.rst`.
      Also the four exceptions it was missing (`SessionError`, `NetconfFramingError`, `TLSError`,
      `UnixSocketError`). `conf.py` mocks `ssh`, so autodoc doesn't need ssh-python.
- [x] Drop the hard-coded `SSHSession.connect()` signature in `transport.rst`; it shows a non-existent `hostkey`
      and misses 9 parameters. Let autodoc generate it, and remove the "keep in sync" comment in `ssh.py`.
- [x] Write `extending.rst` (currently a single "TODO"): device handlers and their hooks, `SessionListener`,
      custom operations by subclassing `RPC` (`_request`, `_assert`, `DEPENDS`, `REPLY_CLS`), vendor operations.
      Also vendor-operation precedence, the catch-all `__getattr__` RPC, and that new transports aren't a stable
      extension point yet. Its examples were run against a mocked session. `Manager.execute` got a docstring and
      a `manager.rst` entry.
- [x] Fix the PyPI page. It renders `README.rst`, which still says "Python 2.7 or Python 3.4+" and stops at 0.6.
      Either point `readme` in `pyproject.toml` at `README.md`, or bring `README.rst` up to date. One README is
      better than two. `readme` now points at `README.md` and `README.rst` is gone; `twine check` passes and the
      metadata is `text/markdown`. Takes effect on PyPI with the next upload (0.9.0rc1).
- [x] Note the paramiko 5 change: SHA-1 `ssh-rsa` is gone entirely, so RSA-key auth to `ssh-rsa`-only devices
      needs `paramiko<5`. No ncclient option can restore it. In `README.md` "Requirements" (whose dependency lines
      were also stale: paramiko 1.7+, setuptools) and in the `disabled_algorithms` docs of `SSHSession.connect`.

### 1.8 CI, packaging and release process

- [x] **DECIDED: the Python floor is `>=3.11` from 0.9.0.** Set `requires-python = ">=3.11"`, update the
      classifiers and the README requirement lines, and drop 3.8–3.10 from CI. 3.8, 3.9 and 3.10 are end-of-life.
      Dropping Pythons isn't an API break: pip won't install 0.9.0 on an older interpreter, and those users stay
      on 0.8.x.
- [x] Add Python 3.14 and 3.15 to the CI matrix (the suite passes on 3.15 locally), and update the classifiers.
- [x] Add a Linux CI job with `ssh-python` installed. It would have caught #690, and it runs the libssh end-to-end
      tests that currently skip.
- [x] Make `release.yaml` idempotent: "Create GitHub release" fails whenever the release was created by hand, so
      every release run shows red (0.7.2 and 0.8.0). It now attaches the distributions to an existing release
      instead. The root cause was creating releases in the web UI: push the tag instead (see 1.10).
- [x] Require approval before publishing: the `release` environment had no protection rules, so anyone able to
      push a `v*` tag published straight to PyPI. `einarnn` is now a required reviewer (a repository setting, not
      in git).
- [x] Publish release candidates to PyPI as pre-releases. `vX.Y.ZrcN` used to reach only TestPyPI, under the name
      `ncclient_test`, which makes them awkward for downstream projects to soak-test. `release.yaml` now publishes
      them to PyPI (only `pip install --pre ncclient` picks them up) and marks their GitHub release as a
      pre-release. `release-test.yaml` still publishes them to TestPyPI as well; drop it if that's no longer
      useful.
- [ ] Add a tag ruleset allowing only `v<semver>` tags, so a `V0.8.0` can't happen again.
- [ ] Confirm Read the Docs builds automatically on push and on new tags. Push: confirmed (`latest` rebuilt within
      seconds of the #693 and #694 merges). Tags: **not** activated. Read the Docs saw `v0.9.0rc1` but left it
      inactive and unbuilt (2026-12-30), so add an automation rule activating tags that match `v*.*.*`, and
      activate `v0.9.0rc1` by hand.

### 1.9 Old open PRs

- [x] #450 (RFC 8526 `<get-data>`, relates to #538): landed, reworked, as #698; #450 closed as superseded.
- [x] #559 (shell commands in `ssh_config`): closed. It let a host name inject shell commands through `%h` (the
      class of OpenSSH's CVE-2023-51385), and `ProxyCommand sh -c "..."` already gives shell features.
- [x] #540 ("more pythonic"): closed 2026-12-29, with a link to the analysis
      ([`540_ANALYSIS.md` at `e64be89`](https://github.com/ncclient/ncclient/blob/e64be89/540_ANALYSIS.md)).

### 1.10 Ship 0.9.0

- [ ] Release notes covering: #593 shim, `TransportPermissionError`, the positional-`connect()` warning, the
      `scp()`/`csr` deprecations, the behaviour fixes in 1.4, the Python 3.11 floor, and the planned 1.0 removals.
      Drafted in `notes.md`, which also covers #705; to be edited by the maintainer before tagging. Also:
  - new: `get_data()` / `GetDataReply` (RFC 8526, #698);
  - behaviour change, #699: a combined `RPCError` (several `<rpc-error>`s) reports `severity == 'warning'` when
    every error is a warning, and its `type`, `tag`, `app_tag`, `path` and `info` are `None` instead of raising
    `AttributeError`;
  - behaviour change, #700: an `<error-severity>` padded with whitespace now raises under the default
    `RaiseMode.ERRORS` (it used to be returned silently);
  - fix, #695: capability URIs that are truncated or have odd parameters are parsed more robustly;
  - new, #612: `disconnect_listener=` on the connect functions takes a `SessionDisconnectListener`, called once
    when an established session is closed unexpectedly (server close, network failure), not for client closes;
  - fix (libssh, provisional): a server EOF now fails pending RPCs with `SessionCloseError` immediately, instead
    of leaving them to time out;
  - fix, #707: `close()` on a TLS or Unix socket session now ends its session thread, which used to poll for the
    life of the process;
  - fix and behaviour change, #708: a synchronous RPC that times out is no longer kept for the life of the
    session. A reply with an unknown `message-id`, e.g. a late one, is logged and dropped; it used to raise
    `OperationError` on the session thread, which ended the session.
  - fix, #715: `manager.connect("router", ...)` with a positional host connects, as `connect_ssh()` does;
    it used to return `None`. Without any host it now raises `TypeError` instead of returning `None`;
  - fix, #710: `replace_namespace()` no longer raises on
    processing instructions or entity references, which broke the Junos handler's `get-schema` workaround;
  - fix, #713: capabilities in the server's hello are stripped of surrounding whitespace, which IOS XE adds to
    one, so they can be looked up; an empty `<capability/>` no longer fails the connection;
  - fix and behaviour change, #718: a received message that isn't UTF-8, or isn't well-formed XML, fails only
    the RPC it answers, at once, with `UnicodeDecodeError` or lxml's `XMLSyntaxError`. It used to close the
    session (not UTF-8) or, if small, be dropped so that the RPC timed out (not well-formed). Messages without a
    `message-id` are logged and dropped. When a handler's `handle_raw_dispatch()` returns `False`, the message
    is no longer dropped: the RPC it answers fails with the parse error;
  - new, #718: the device handler hook `decode_message(data)` decodes received messages, strict UTF-8 by default,
    for devices that send something else; `examples/base/nc14.py` overrides it with a handler passed as
    `device_params={'handler': ...}`;
  - fix, #717/#718: a string's XML declaration no longer changes how `to_ele()` and `parse_root()` parse it
    (`'<?xml version="1.0" encoding="ISO-8859-1"?><a>café</a>'` gave `cafÃ©`); `to_xml()` works for any
    encoding, including `None` and `"unicode"`; the Junos and ALU reply transforms accept replies that start
    with an XML declaration;
  - new, provisional, #711: YANG Push and dynamic subscriptions (RFC 8639/8641):
    `establish_subscription` (with a callback and errback per subscription), `modify_subscription`,
    `delete_subscription` and `kill_subscription`, and the `YangPushNotification` and
    `SubscriptionStateNotification` that `take_notification()` now returns for those notifications (subclasses
    of `Notification`). For users of the CiscoDevNet fork: on IOS XE (`device_params={'name': 'iosxe'}`),
    `establish_subscription` and `delete_subscription` are the fork's pre-RFC versions, with its signatures and
    reply attributes; validation errors are `ValueError`, not `YangPushError`. Behaviour change: those four
    method names used to reach the catch-all RPC (`m.establish_subscription(...)` sent a raw
    `<establish-subscription>`); they are now real operations.
  - behaviour change: ncclient's modules import what they use from `ncclient.xml_` by name instead of with
    `import *`, so `ncclient.operations.rpc`, `.edit`, `.retrieve` and the other operation modules,
    `ncclient.transport.session`, the vendor `rpc` modules and the H3C and Huawei device modules no longer
    re-export `ncclient.xml_`'s names (`from ncclient.operations.rpc import *` no longer brings in `sub_ele`).
    Import them from `ncclient.xml_`. `ncclient.manager` still re-exports them until 1.0.
  - fix, #721: HP Comware's `cli_display()` and `cli_config()` raise `TypeError` for commands that aren't a `str`
    or a `list`; they raised `NameError` (`unicode`).
  - dependencies: lxml's floor is 4.9.3 (was 3.3.0, which doesn't build on Python 3.11); paramiko 3.2.0 and
    ssh-python 1.1.1 are unchanged. CI now tests these minimum versions.
  - fix and behaviour change, #726: a late reply no longer ends the session with the Junos handler's
    `use_filter=True` SAX parser either (a regression in 0.9.0rc1 from #708); an `<rpc-reply>` without a
    `message-id` is logged and dropped, and the RPC it answers times out. It used to raise on the session
    thread, which ended the session;
  - fix: setting `rpc.is_async = True` on an operation raised `AttributeError` (it checked a `can_pipeline`
    that no session has).
  - new, #732: `NCElement.root`, the transformed reply as an lxml element (the one `xpath()` and `find()`
    search), so PyEZ and NAPALM can stop reading the private `_NCElement__doc`, which a test keeps working
    meanwhile; `examples/base/nc15.py` uses it.
- [ ] Tag `v0.9.0rc1`, soak, then `v0.9.0`. `v0.9.0rc1`: tagged and published 2026-12-30 (PyPI pre-release,
      GitHub pre-release with the notes; `releases/latest` is still v0.8.0). Release by tag, never in the web UI:
      `git tag -a v0.9.0rc1 -m "ncclient 0.9.0rc1" && git push origin v0.9.0rc1` (one tag by name, never
      `--tags`), approve the `release` deployment, then add the contents of `notes.md` above the generated notes
      ("What's Changed", "New Contributors"), keeping those. A PyPI version can't be re-uploaded: yank and bump
      instead.
  - For `v0.9.0`: drop the release-candidate line at the top of `notes.md`, and point its docs links at
    Read the Docs `v0.9.0` instead of `latest`.
  - After `v0.9.0` is released, delete `notes.md`.

---

## Phase 2: v1.0.0rc1 (the breaking removals)

Give users time on 0.9.0's warnings before starting this phase; how long is the main schedule driver.

- [ ] Make `connect()` arguments after `host` and `port` keyword-only on `SSHSession`, `TLSSession` and
      `LibSSHSession`; delete `ncclient/_deprecation.py` if nothing else uses it.
- [ ] Remove `ncclient.transport.errors.PermissionError`.
- [ ] Remove `Manager.scp()` and `Session.scp()`.
- [ ] Remove `CsrDeviceHandler` and the `csr` device name.
- [ ] Add `__all__` to `manager`, `xml_`, `capabilities`, `devices` and `transport.errors` per `PUBLIC_API_DRAFT.md`
      §2. This narrows `import *`, which is why it waits for 1.0. ncclient's own `from ncclient.xml_ import *`
      lines are already explicit imports, except `manager`'s compatibility re-export, which goes with its
      `__all__`.
- [x] Set dependency floors that are actually tested (`lxml>=3.3.0` is a 2014 release nothing tests), and add a
      CI job that installs the minimum versions. Done for 0.9.0: `lxml>=4.9.3`; `check_min_deps` installs the
      `pyproject.toml` floors on Python 3.11, on Linux (with `[libssh]`) and Windows.
- [ ] Update `test/unit/test_public_api.py`: `__all__` assertions for the new lists, keyword-only signatures,
      removed names gone.
- [ ] Update `docs/source/api_stability.rst` for 1.0: SemVer applies, the 0.9 deprecations are removed, and the new
      `__all__` lists are in place.

### Quality gates before tagging rc1

- [ ] CI green on every supported Python, including the newest release, with no flaky tests.
- [ ] The ssh-python CI job green.
- [ ] Docs published on Read the Docs `stable`, every Tier 1 and Tier 2 name documented.
- [ ] Coverage at or above today's ~88%.

---

## Phase 3: v1.0.0

- [ ] Soak `v1.0.0rc1` on real devices: at least Junos, IOS-XR and IOS-XE, plus one non-Cisco/Juniper vendor if
      possible. Ask PyEZ, NAPALM and Ansible `netcommon` to run their test suites against the rc.
- [ ] Fix anything found as `rc2`, `rc3`, … (fixes only, no features).
- [ ] Tag `v1.0.0`; release notes list every removal with its replacement.
- [ ] Close #417.

---

## After 1.0: additive work for 1.x

None of these blocks 1.0, and all can be added without breaking anything.

- ~~#612 disconnect notification (callback or listener on `connect()`).~~ Done in 0.9.0 (#706).
- **DECIDED (2026-12-30): #225 futures-style async RPCs, in 1.1**, not 0.9.0 (rc1 is out) or 1.0 (removals only).
  The `RPC` that `async_mode` returns becomes a future:
  - `result(timeout=None)`: the synchronous half of `_request()`, moved unchanged, so the synchronous path is
    `return self.result(self._timeout)`;
  - `done()`, and `add_done_callback(fn)`, called once the reply or error arrives (at once if it has);
  - `__await__`, bridged with `loop.call_soon_threadsafe`, for `await m.get_config(...)` and `asyncio.gather()`.

  Semantics: in async mode, a `result(timeout)` that gives up waiting leaves the RPC pending, as
  `concurrent.futures` does; only the synchronous path unregisters it (#708). Provisional in its first release.
  First commit: `RPCReplyListener.callback()` delivers the reply while holding its non-reentrant `Lock`, so a done
  callback that sends another RPC would deadlock the session thread; pop the RPC under the lock and deliver it
  outside. Not a live bug before this (nothing in `deliver_reply()` takes that lock). Document that `connect()`
  and `close_session()` still block (use `asyncio.to_thread`), and that parsing a huge reply in `result()` blocks
  the event loop.
- **Non-goal for the core package: native asyncio** (an `AsyncManager` on asyncio transports). It is the only
  answer to #582's scale limit (2 threads per session, about 4K devices on 16 cores), and futures don't change
  the thread count. But paramiko is thread-based, so SSH would need a second stack on asyncssh (check its
  licence), device handlers' paramiko `connect` parameters would need mapping, and the test matrix would roughly
  double. If it's ever built, it's a separate package or a provisional transport.
- ~~#538 / #450 `<get-data>` (NMDA, RFC 8526).~~ Done in 0.9.0 (#698).
- ~~#500 YANG-Push (RFC 8639/8641).~~ Moved to 0.9.x as #711 (see 1.2).
- #179 Junos `get_configuration` attributes (`inherit`, `groups`, `database`).
- #475 more `ssh_config` support (e.g. `ProxyJump`). Keep `ssh_config` opt-in for good: making it the default is
  a behaviour change that's hard to justify.
- Promote libssh from provisional to stable once the ssh-python CI job has a track record.
- Type hints and `py.typed`, added gradually (only 2 modules are annotated today).
- `Manager.__dir__`: list the `OPERATIONS` keys and this handler's vendor operations, so REPLs and Jupyter
  complete operation names per device. If explicit `Manager` methods are ever added, they must resolve as
  `__getattr__` does (vendor first, then `OPERATIONS`), through one shared helper.
- Optionally, a `manager.pyi` stub with keyword signatures taken from the snapshot-tested `request()` signatures.
  `commit` and `rpc` need `**kwargs`, since the vendor versions take different arguments. Only if users ask for
  typing.

---

## Decisions still open

| Where | Question | Recommendation |
|---|---|---|
| Phase 2 | How long 0.9.0's warnings get before 1.0.0rc1 | At least one quarter, so downstream projects see the warnings in a release cycle |
| 1.0 API | Is `Manager.__getattr__`'s catch-all public? Any unknown attribute is sent as an RPC (`m.get_confg()` sends `<get-confg/>`, and `hasattr(m, "x")` is always `True`) | Keep it and document it as public in `docs/source/api_stability.rst` (`extending.rst` already describes it); removing it would break code that depends on it, and `m.rpc()` covers the explicit case |
