**0.9.0rc4 is a release candidate.** Install it with `pip install ncclient==0.9.0rc4`, and please report problems as issues.

0.9.0 gets ncclient ready for 1.0. It defines the public API and the compatibility rules 1.0 will follow, warns about everything 1.0 removes, adds YANG Push, `<get-data>` and disconnect notification, and fixes a batch of hangs and parsing bugs.

**Before you upgrade:**

- Python 3.11 or later is required. pip won't install 0.9.0 on Python 3.8–3.10, so those users stay on 0.8.x.
- lxml 4.9.3 or later is required.
- Read the behaviour changes below: most are fixes, but some change what your code sees.
- Run your tests with `python -W error::DeprecationWarning` to find what 1.0 will break.

## Public API and 1.0

The new [API stability](https://ncclient.readthedocs.io/en/latest/api_stability.html) page says which names are public, what minor and major releases may change, and how deprecations work. From 1.0, ncclient follows semantic versioning for that API.

### Deprecated in 0.9.0, removed in 1.0

| Deprecated | Use instead |
| :--------- | :---------- |
| More than two positional arguments to a transport's `connect()` (`DeprecationWarning`) | Keyword arguments after *host* and *port* |
| `ncclient.transport.errors.PermissionError` (documentation only: a runtime warning would break `import *`) | `ncclient.transport.TransportPermissionError`, the same class |
| `Manager.scp()` (`DeprecationWarning`) | Nothing: it only ever raised `NotImplementedError` |
| `device_params={'name': 'csr'}` (`DeprecationWarning`) | `device_params={'name': 'iosxe'}` |

1.0 also adds `__all__` to `ncclient.manager`, `xml_`, `capabilities`, `devices` and `transport.errors`, so `import *` from them will bring in only their public names.

## Behaviour changes

- #711: `establish_subscription`, `modify_subscription`, `delete_subscription` and `kill_subscription` are now real operations (see YANG Push below). They used to reach the catch-all RPC: `m.establish_subscription(...)` sent a raw `<establish-subscription>`.
- #718: a received message that isn't UTF-8, or isn't well-formed XML, fails only the RPC it answers, at once, with `UnicodeDecodeError` or lxml's `XMLSyntaxError`. It used to close the session (not UTF-8) or, if small, be dropped so that the RPC timed out (not well-formed). Messages without a `message-id` are logged and dropped. When a device handler's `handle_raw_dispatch()` returns `False`, the message is no longer dropped: the RPC it answers fails with the parse error.
- #708: a synchronous RPC that times out is no longer kept for the life of the session. A reply with an unknown `message-id`, such as a late one, is logged and dropped. It used to raise `OperationError` on the session thread, which ended the session. 0.9.0rc1 still ended the session for the Junos handler with `use_filter=True` (#726).
- #726: an `<rpc-reply>` without a `message-id` is logged and dropped, and the RPC it answers times out. It used to raise on the session thread, which ended the session.
- #699: an `RPCError` that combines several `<rpc-error>`s reports `severity == 'warning'` when every error is a warning, and its `type`, `tag`, `app_tag`, `path` and `info` are `None` instead of raising `AttributeError`.
- #700: an `<error-severity>` padded with whitespace raises under the default `RaiseMode.ERRORS`. It used to be returned silently.
- #715: `manager.connect()` without any host raises `TypeError`. It used to return `None`.
- ncclient no longer resolves the entities a DTD declares, in a device's replies or in XML strings passed to it. With lxml older than 6.1.3, a device could make ncclient open local files. With lxml older than 5.0, it could also put their contents in a reply, or, with `huge_tree`, expand a "billion laughs" of under 1KB to hundreds of megabytes. Predefined entities such as `&amp;` and character references such as `&#65;` still work. NETCONF doesn't use DTDs.
- `ncclient.operations.rpc`, `.edit`, `.retrieve` and the other operation modules, `ncclient.transport.session`, the vendor `rpc` modules and the H3C and Huawei device modules no longer re-export `ncclient.xml_`'s names: `from ncclient.operations.rpc import *` no longer brings in `sub_ele`. Import them from `ncclient.xml_`. `ncclient.manager` still re-exports them until 1.0.

## New

- **YANG Push and dynamic subscriptions** (RFC 8639/8641, #711), provisional: `establish_subscription()`, with a callback and errback per subscription, `modify_subscription()`, `delete_subscription()` and `kill_subscription()`. `take_notification()` returns their notifications as `YangPushNotification` and `SubscriptionStateNotification`, subclasses of `Notification`. Provisional means the API may still change in a 0.9.x release. See [Dynamic subscriptions and YANG Push](https://ncclient.readthedocs.io/en/latest/operations.html#yang-push) and `examples/base/nc13.py`.
  - For users of the CiscoDevNet fork: on IOS XE (`device_params={'name': 'iosxe'}`), `establish_subscription()` and `delete_subscription()` are the fork's pre-RFC versions, with its signatures and reply attributes. Validation errors are `ValueError`, not `YangPushError`.
- **`get_data()`** and `GetDataReply`: RFC 8526 `<get-data>` for NMDA datastores (#698).
- **Disconnect notification** (#612): the connect functions take `disconnect_listener=`, a `SessionDisconnectListener` that is called once when an established session is closed unexpectedly, by the server or by a network failure, but not when you close it. See `examples/base/nc12.py`.
- **`decode_message(data)`**, a device handler hook (#718): decodes received messages, strict UTF-8 by default, for devices that send something else. `examples/base/nc14.py` overrides it with a handler passed as `device_params={'handler': ...}`. See [Devices that don't send UTF-8](https://ncclient.readthedocs.io/en/latest/extending.html#decoding-messages).
- **Reply attributes on `NCElement`** (#593): when a device handler transforms replies (Junos, for example), synchronous operations return an `NCElement` instead of an `RPCReply`, so `reply.ok`, `reply.errors` and `reply.data` raised `AttributeError`. `NCElement` now has `ok`, `error`, `errors`, `xml` and `data`, taken from the untransformed reply; `data` exists only when that reply has it.
- **`NCElement.root`** (#732): the transformed reply as an lxml element, the one `xpath()` and `find()` search, without reparsing `data_xml`. Use it instead of the private `_NCElement__doc`, which still works for now. See `examples/base/nc15.py`.
- `Manager.device_handler`: the device handler chosen by `device_params`, read-only.
- `ncclient.transport.TransportPermissionError`, replacing `PermissionError`, which shadowed the builtin under `import *`.
- `ncclient.operations.__all__` and `ncclient.transport.__all__` list the classes and exceptions they were missing (`LockContext`, `GetSchemaReply`, `SessionError`, `HelloHandler` and others).
- Python 3.14 and 3.15 are supported and tested.

## Fixes

- Hangs:
  - `connect(timeout=None)` waits at most 60 seconds for the server's `<hello>`. It waited for ever when a server authenticated but never sent one, a regression from the #550 fix.
  - `close()` on SSH and libssh sessions waits at most 60 seconds for the session thread, then logs a warning (#394).
  - #707: `close()` on a TLS or Unix socket session ends its session thread, which used to poll for the life of the process.
- #561: the `ncclient` logger has a `NullHandler`, so applications that don't configure logging no longer get paramiko's errors on stderr.
- #715: `manager.connect("router", ...)` with a positional host connects, as `connect_ssh()` does. It used to return `None`.
- #713: capabilities in the server's hello are stripped of surrounding whitespace, which IOS XE adds to one, so they can be looked up. An empty `<capability/>` no longer fails the connection.
- #695: capability URIs that are truncated or have odd parameters are parsed more robustly.
- #717, #718: a string's XML declaration no longer changes how `to_ele()` and `parse_root()` parse it (`'<?xml version="1.0" encoding="ISO-8859-1"?><a>café</a>'` gave `cafÃ©`). `to_xml()` works for any encoding, including `None` and `"unicode"`. The Junos and ALU reply transforms accept replies that start with an XML declaration.
- #710: `replace_namespace()` no longer raises on processing instructions or entity references, which broke the Junos handler's `get-schema` workaround.
- #705: `sub_ele()` puts the new element in its parent's namespace when that is the default namespace, as it is in parsed XML, so `find()` and XPath by qualified name locate it. The serialized XML is unchanged.
- #721: HP Comware's `cli_display()` and `cli_config()` raise `TypeError` for commands that aren't a `str` or a `list`. They raised `NameError`.
- Setting `rpc.is_async = True` on an operation no longer raises `AttributeError`.
- `from ncclient.transport import *` no longer raises `AttributeError` on Windows.
- libssh transport (provisional):
  - a server EOF fails pending RPCs with `SessionCloseError` at once, instead of leaving them to time out;
  - `connect()` closes its socket when it fails, for example after refusing a host key;
  - libssh gets its own duplicate of the socket descriptor. libssh and ncclient both closed the same one, which could close an unrelated socket that had reused the number;
  - the unsupported-argument warning has its closing quote, and `connect()` with `sock_fd` no longer prints the descriptor.

## Packaging

- Python 3.11 or later.
- lxml 4.9.3 or later. The old floor, 3.3.0, doesn't build on Python 3.11. paramiko 3.2.0 and ssh-python 1.1.1 are unchanged. CI now tests these minimum versions.
- Release candidates are published to PyPI as pre-releases, for `pip install --pre ncclient`.
- The PyPI page is rendered from `README.md`; the outdated `README.rst` is gone.
- paramiko 5 removed the SHA-1 `ssh-rsa` signature algorithm entirely, so RSA key authentication to devices that only accept `ssh-rsa` fails, and no ncclient option can restore it. Use `pip install "paramiko<5"` for those devices, or move them to Ed25519, ECDSA or RSA with SHA-2. This is paramiko's change, now documented in the README and in `SSHSession.connect()`.

## Documentation

New pages: [API stability](https://ncclient.readthedocs.io/en/latest/api_stability.html), and [Extending ncclient](https://ncclient.readthedocs.io/en/latest/extending.html), on device handlers and their hooks, session listeners, and custom and vendor operations. The connect functions (`connect_tls()`, `connect_uds()`, `connect_libssh()`, `connect_ioproc()`, `call_home()`) and the TLS, Unix socket and libssh transports are now documented.

**Full Changelog**: https://github.com/ncclient/ncclient/compare/v0.8.0...v0.9.0
