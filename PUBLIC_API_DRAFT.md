# ncclient public API: draft definition for 1.0

> **Superseded for users by the docs page [`docs/source/api_stability.rst`](docs/source/api_stability.rst)**
> ("API stability and versioning"), which states the rules, the tiers and the versioning policy. This file stays
> as the maintainers' record of the decisions (A–G) and their rationale. Change the docs page, not this list.

Status: **draft for maintainer review** (2026-12-28, drafted against `master` @ `b5ab946`).

Decisions A–G were accepted. Branch `feat/public-api-0.9` implements the 0.9 part of each; §8 records what was done and where it differs from the original recommendation.

The basis for this draft:
- an inventory of every non-underscore name in `ncclient/` and what the Sphinx docs cover;
- what three major dependents actually import or reach into: Juniper PyEZ (`py-junos-eznc`), NAPALM, and Ansible `ansible.netcommon`.

Sections marked **DECISION** need a maintainer call.

---

## 1. Rules

1. **Only names listed in §2–§4 are covered by SemVer.**
   - Everything else is private and may change in any release.
   - So is any name or attribute beginning with `_`, except the documented extension hooks in §3.4.
2. **Within 1.x**, these are allowed in **minor** releases:
   - new modules, names, parameters with defaults, `Manager` operations and device-handler hooks.
3. **Needs a major release** (2.0):
   - removing or renaming a listed name;
   - changing a listed signature incompatibly;
   - changing documented behaviour, or the types and attributes of returned objects.

   It must be preceded by at least one minor release that emits a `DeprecationWarning`.
4. **What a signature covers:**
   - Parameter **names** are public for keyword use.
   - Positional use is only guaranteed for leading parameters marked as positional (see §6 decision C).
5. **Exceptions:** the exception *classes* and their inheritance are public. Message text isn't.
6. **Logging:** the logger hierarchy (`ncclient`, `ncclient.transport.ssh`, …) is public, so users can configure it. Log message content isn't.
7. **Enforcement:**
   - A unit test (`test/unit/test_public_api.py`) snapshots the public surface, so accidentally removing a name fails CI.
   - The existing `__all__` lists (`ncclient.transport`, `ncclient.operations`) were extended in 0.9; extending is additive.
   - New `__all__` lists for `manager`, `xml_`, `capabilities`, `devices` and `transport.errors` are **deferred to 1.0**. A new `__all__` *narrows* `from X import *`, which breaks callers who rely on incidentally exported names (ncclient's own code does `from ncclient.xml_ import *` 18 times). Until then the snapshot test lists the public names explicitly.

---

## 2. Tier 1: Public (end-user API)

### 2.1 Connection entry points: `ncclient.manager`

| Name | Notes |
|---|---|
| `connect(**kwargs)` | Dispatches to SSH (or libssh, or Junos on-box I/O) |
| `connect_ssh(...)` | Keyword parameters are those of `SSHSession.connect` (§3.2) |
| `connect_tls(...)` | Keyword parameters are those of `TLSSession.connect`. **Undocumented today** |
| `connect_uds(...)` | Unix domain socket. **Undocumented today** |
| `call_home(...)` | RFC 8071. **Undocumented today** |
| `connect_ioproc(...)` | Junos on-box. **Undocumented today** |
| `OPERATIONS` | Documented as a customisation point (the registry of `Manager` operations) |
| Manager-level parameters | `device_params`, `manager_params`, `nc_params`, `errors_params` (including `raise_mode`, `ignore_errors`) |

Private: `make_device_handler`, `logger`.

### 2.2 `Manager`

- **Operations:**
  - every entry in `OPERATIONS` (`get`, `get_config`, `edit_config`, `copy_config`, `delete_config`, `dispatch`, `lock`, `unlock`, `close_session`, `kill_session`, `commit`, `cancel_commit`, `discard_changes`, `validate`, `create_subscription`, `get_schema`, `poweroff_machine`, `reboot_machine`, `rpc`);
  - plus the vendor operations a device handler adds (§3.1).

  Each operation's signature is its operation class's `request()` signature.
- **Methods:** `execute(cls, *args, **kwargs)`, `locked(target)` (returns a context manager), `take_notification(block=True, timeout=None)`, `session()`, `force_close()`, and the context-manager protocol.
- **Properties:** `timeout`, `async_mode`, `raise_mode`, `huge_tree`, `HUGE_TREE_DEFAULT`, `client_capabilities`, `server_capabilities`, `session_id`, `connected`, `channel_id`, `channel_name`.
- **Add before 1.0 (additive):** a read-only `device_handler` property. PyEZ reaches into `_conn._device_handler.transform_reply`.
- **Remove at 1.0:** `scp()`. It's a public stub that only raises `NotImplementedError`.

### 2.3 Replies and operations: `ncclient.operations`

| Name | Public surface |
|---|---|
| `RPCReply` | `ok`, `error`, `errors`, `xml` |
| `GetReply` | Adds `data`, `data_ele`, `data_xml` |
| `GetSchemaReply` | Returned by `get_schema`. Added to `__all__` in 0.9 |
| `RPCError` | `type`, `tag`, `app_tag`, `severity`, `path`, `message`, `info`, `errlist`, `xml`, `to_dict()` |
| `RaiseMode` | `NONE`, `ERRORS`, `ALL` |
| `RPC` | For async mode: `event`, `reply`, `error`, `id`. Subclassing is the extension API (§3.4) |
| Operation classes | Those in `operations.__all__` (`Get`, `GetConfig`, `EditConfig`, …), as names for `Manager.execute()` and for subclassing |
| `LockContext` | Returned by `Manager.locked()`. Public as a type, not for direct construction |
| `OperationError`, `TimeoutExpiredError`, `MissingCapabilityError`, `WithDefaultsError` | Exceptions raised to users. All added to `__all__` in 0.9 |

Private: `RPCReplyListener`, `ncclient.operations.util` (`build_filter`, …), `PC_URN`, `logger`.

**DECISION A (#593):** sync operations return `NCElement` instead of `RPCReply` for handlers with `transform_reply()`. Freeze that as-is, or add a shim so `NCElement` exposes `ok`, `errors` and `data` in 0.9? Recommendation: add the shim.

**Done (0.9):** `NCElement` now has `ok`, `error`, `errors`, `xml` and `data`, delegating to the original untransformed reply. `data` exists only when the original reply has it (`GetReply`); `data_xml` remains the transformed view.

### 2.4 Exceptions

- `ncclient.NCClientError`, the base class.
- `ncclient.transport`:
  - `TransportError`, `SessionError`, `AuthenticationError`, `SessionCloseError`, `SSHError`, `SSHUnknownHostError`, `NetconfFramingError`, `TLSError`, `UnixSocketError`.
  - `SessionError`, `NetconfFramingError`, `TLSError` and `UnixSocketError` were missing from `transport.__all__`; added in 0.9.
- `ncclient.operations`: see §2.3.

**DECISION B:** `ncclient.transport.errors.PermissionError` (raised by Junos on-box `connect_ioproc`) shadows Python's builtin `PermissionError` under `import *`. Recommendation:
- add the alias `TransportPermissionError` (the same class), export only that name, and keep `PermissionError` as a deprecated alias;
- or, if you don't mind the shadowing, leave it as it is.

**Done (0.9):** the class is now `TransportPermissionError`, exported from `ncclient.transport`. `ncclient.transport.errors.PermissionError` remains as a plain alias (same class), documented as deprecated, removed in 1.0. There is **no runtime warning**: a PEP 562 `__getattr__` warning would drop the name from `from ncclient.transport.errors import *`, which would break callers before 1.0.

### 2.5 XML helpers: `ncclient.xml_`

**Public:**
- **Builders and converters:** `to_ele`, `to_xml`, `new_ele`, `new_ele_ns`, `new_ele_nsmap`, `sub_ele`, `sub_ele_ns`, `qualify`, `parse_root`, `validated_element`.
- **`NCElement`:** `xpath`, `find`, `findtext`, `findall`, `tostring`, `data_xml`, `remove_namespaces`.
- **`XMLError`.**
- **`XPATH_NAMESPACES`:** the registry for global XPath prefixes, which since #681 is the way to register prefixes for every query.
- **Namespace constants:** `BASE_NS_1_0`, `YANG_NS_1_0`, `NETCONF_MONITORING_NS`, `NETCONF_NOTIFICATION_NS`, `NETCONF_WITH_DEFAULTS_NS`, and the vendor constants (`NXOS_1_0`, `NXOS_IF`, `JUNIPER_1_1`, `HUAWEI_NS`, `HW_PRIVATE_NS`, `H3C_*`, `ALU_CONFIG`, `SROS_GLOBAL_OPS_NS`, `TAILF_*`, `CISCO_CPI_1_0`, `FLOWMON_1_0`). Their **values** are stable.

**Private:** `parser`, `huge_parser`, `parent_ns`, `yang_action`, `replace_namespace`.

### 2.6 Capabilities: `ncclient.capabilities`

- **Public:** `Capabilities` (membership test with `in`, iteration, `add`, `remove`) and `Capability`.
- **Private:** `schemes`, `logger`.

### 2.7 Device selection

- **Public:** the `device_params={'name': ...}` names: `default`, `junos`, `nexus`, `iosxr`, `iosxe`, `huawei`, `huaweiyang`, `h3c`, `hpcomware`, `alu`, `sros`, `ericsson`, `ciena`.
- **Public:** `ncclient.devices.get_supported_devices()` and `get_supported_device_labels()`.
- **Remove at 1.0:** `csr`, which already emits `DeprecationWarning` and is replaced by `iosxe`.

### 2.8 Misc

`ncclient.__version__`.

---

## 3. Tier 2: Extension API (stable, for integrators and handler/transport authors)

These follow the same SemVer rules, but they're documented for people who extend ncclient, not everyday users. New **optional** hooks may be added in minor releases.

### 3.1 Device handlers: `ncclient.devices`

- **Subclassing:** `DefaultDeviceHandler`, passed in with `device_params={'handler': MyHandler}`.
- **Hook methods:** `add_additional_ssh_connect_params`, `add_additional_netconf_params`, `get_capabilities`, `get_xml_base_namespace_dict`, `get_xml_extra_prefix_kwargs`, `get_ssh_subsystem_names`, `is_rpc_error_exempt`, `perform_qualify_check`, `add_additional_operations`, `handle_raw_dispatch`, `handle_connection_exceptions`, `reply_parsing_error_transform`, `transform_reply`, `transform_edit_config`, `get_xml_parser`.
- **Vendor handler classes:** `JunosDeviceHandler`, `NexusDeviceHandler`, … PyEZ imports `JunosDeviceHandler`.

### 3.2 Session and transport layer: `ncclient.transport`

- **`Session`:** `add_listener`, `remove_listener`, `get_listener_instance`, `connected`, `id`, `client_capabilities`, `server_capabilities`. Reached through `Manager.session()`; PyEZ currently uses `_conn._session.add_listener`.
- **Listeners:** `SessionListener` (`callback`, `errback`), `HelloHandler` (PyEZ imports it) and `NetconfBase`.
- **Transport classes:**
  - `SSHSession`: `connect(...)` with its documented keyword parameters (including `channel=`), plus `close`, `load_known_hosts` and `transport`;
  - `TLSSession` and `UnixSocketSession`: `connect(...)`;
  - all three are built from a device handler.

**DECISION C (§1.4):** do the `connect()` methods become keyword-only after `host`/`port` in 1.0? `SSHSession.connect` has 22 positional-or-keyword parameters today. Recommendation:
- keyword-only after `host` and `port`;
- 0.9 warns on positional use beyond the second argument.

**Done (0.9):** `SSHSession`, `TLSSession` and `LibSSHSession` `connect()` emit a `DeprecationWarning`, attributed to the first caller outside ncclient (so `manager.connect_ssh(...)` users see their own line), when given more than 2 positional arguments. `UnixSocketSession.connect(path, timeout)` is exempt: two parameters, nothing to fix. Keyword-only signatures land in 1.0.

### 3.3 Vendor operations: `ncclient.operations.third_party.<vendor>.rpc`

- **Public:** the classes behind vendor `Manager` methods. PyEZ imports `juniper.rpc.ExecuteRpc`.
- **Stable:** their `request()` signatures.

### 3.4 Custom operations: subclassing `RPC`

This is documented in `operations.rst`, so these underscore-prefixed members are **explicitly part of the Extension API**:
- `RPC._request(op)`;
- `RPC._assert(capability)`;
- the class attributes `DEPENDS` and `REPLY_CLS`;
- plus `request`, `raise_mode`, `is_async`, `timeout` and `huge_tree`.

8 in-tree vendor modules already use `self._request`.

**DECISION D:** keep the underscore names as documented exceptions, or add public aliases (`send_request`, `assert_capability`) in 0.9 and deprecate the underscore forms? Recommendation: keep them as they are, and document the exception. Renaming costs every extension author for no real benefit.

---

## 4. Tier 3: Provisional (no stability guarantee until promoted)

- **The libssh transport:** `manager.connect_libssh`, `use_libssh=True`, `ncclient.transport.libssh.LibSSHSession`, and the `ncclient[libssh]` extra.
- **Why it's provisional:**
  - this cycle produced a threading rewrite (#679), a host-key bypass (#686), an import crash (#690) and a socket leak;
  - CI doesn't run it against real ssh-python.
- **Promotion:** to Tier 1 in a 1.x minor release, once a CI job with ssh-python has a track record.

**DECISION E:** confirm that libssh is provisional for 1.0.

---

## 5. Private (explicit, non-exhaustive)

- **Rule:** anything beginning with `_` (`Manager._session`, `_device_handler`, `_timeout`, …), except §3.4.
- **Modules:** `ncclient.transport.parser`, `ncclient.transport.notify`, `ncclient.transport.third_party.*`, `ncclient.operations.util`, `ncclient.logging_`, `ncclient.debug`, `ncclient._version`.
- **Other names:**
  - `RPCReplyListener`, `NotificationHandler`;
  - the `MSG_DELIM`, `END_DELIM` and `TICK` constants;
  - `manager.make_device_handler`;
  - how `Manager.__getattr__` dispatches operations.
- **Behaviour:** the threading and selector model inside sessions.

---

## 6. Gaps to close before 1.0 (found while drafting)

| Gap | Fix | Breaking? |
|---|---|---|
| PyEZ uses `_conn._device_handler` | Add a read-only `Manager.device_handler` property | No |
| PyEZ uses `_conn._session.add_listener` | Already covered by `Manager.session()` (0.8.0); tell PyEZ to switch | No |
| Ansible uses `manager._timeout` | `Manager.timeout` already exists; tell Ansible to switch | No |
| `transport.__all__` is missing 4 exceptions | Add them. **Done (0.9)**, together with `HelloHandler`, `NetconfBase` and `TransportPermissionError` | No |
| `operations.__all__` is missing 6 names. `LockContext`, `OperationError`, `TimeoutExpiredError` and `MissingCapabilityError` can already be imported from `ncclient.operations` but aren't listed. `GetSchemaReply` and `WithDefaultsError` are reachable only through submodules. | Add all 6 (and import the last 2 in `operations/__init__.py`). **Done (0.9)**, together with `CloseSession` and `KillSession`, which were also missing | No |
| No `__all__` in `manager`, `xml_`, `capabilities` or `devices` | Add them per §2, **in 1.0** | Yes: narrows `import *` (see §1.7) |
| `transport.__all__` listed `UnixSocketSession` unconditionally, so `from ncclient.transport import *` raised `AttributeError` on Windows | Only append it where it's importable. **Done (0.9)** | No (fixes a crash) |
| `Manager.scp()` stub | Deprecate in 0.9, remove in 1.0 | Technically yes |
| `CsrDeviceHandler` / `csr` | Remove in 1.0 (deprecated since 0.7.x) | Yes (already deprecated) |
| `extending.rst` is a single "TODO" | Document §3 | No |
| Undocumented entry points and transports (§2.1, §3.2) | Document them | No |

---

## 7. Decisions summary

| # | Question | Recommendation |
|---|---|---|
| A | #593: shim `NCElement` with `ok`, `errors`, `data`, or freeze | Shim, in 0.9 |
| B | `PermissionError` shadowing the builtin | Alias as `TransportPermissionError`; deprecate the old name (docs only, no runtime warning) |
| C | Keyword-only `connect()` parameters after `host`/`port` | Yes in 1.0; warn in 0.9 |
| D | Underscore names in the `RPC` extension API | Keep them, as documented exceptions |
| E | libssh transport provisional for 1.0 | Yes |
| F | Transport classes in Tier 2 (Extension), not Tier 1 | Yes |
| G | Enforce with `__all__` plus a public-surface snapshot test | Yes; new `__all__` lists wait for 1.0 |

---

## 8. Implemented on `feat/public-api-0.9`

| # | 0.9 change | Deferred to 1.0 |
|---|---|---|
| A | `NCElement.ok/error/errors/xml/data` shim (fixes #593) | — |
| B | `TransportPermissionError`; `PermissionError` kept as a documented, deprecated alias | Remove `PermissionError` |
| C | `DeprecationWarning` for >2 positional arguments to SSH/TLS/libssh `connect()` | Make them keyword-only |
| D | Nothing to change; documented in §3.4 | — |
| E | libssh marked provisional in `LibSSHSession` and `connect_libssh` docstrings | — |
| F | Nothing to change; documented in §3.2 | — |
| G | Extended `operations.__all__` and `transport.__all__`; snapshot test `test/unit/test_public_api.py` | New `__all__` for `manager`, `xml_`, `capabilities`, `devices`, `transport.errors` |

Still open from §6: `Manager.device_handler`, `scp()` deprecation, `csr` removal, `extending.rst`, documenting the undocumented entry points.
