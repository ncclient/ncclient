:mod:`~ncclient.operations` -- Everything RPC
=============================================

.. module:: ncclient.operations
    :synopsis: Everything RPC

.. autoclass:: RaiseMode
    :members: NONE, ERRORS, ALL

Base classes
------------

.. autoclass:: RPC
    :members: DEPENDS, REPLY_CLS, _assert, _request, request, event, error, reply, raise_mode, is_async, timeout, huge_tree

.. autoclass:: RPCReply
    :members: xml, ok, error, errors, _parsing_hook

.. autoexception:: RPCError
    :show-inheritance:
    :members: type, severity, tag, path, message, info

Operations
----------

Retrieval
..........

.. autoclass:: Get
    :members: request
    :show-inheritance:

    .. autoattribute:: REPLY_CLS

.. autoclass:: GetConfig
    :members: request
    :show-inheritance:

    .. autoattribute:: REPLY_CLS

.. autoclass:: GetReply
    :show-inheritance:
    :members: data, data_ele, data_xml

.. autoclass:: GetData
    :members: request
    :show-inheritance:

    .. autoattribute:: REPLY_CLS

.. autoclass:: GetDataReply
    :show-inheritance:

.. autoclass:: Dispatch
    :members: request
    :show-inheritance:

    .. autoattribute:: REPLY_CLS

.. autoclass:: GetSchema
    :members: request
    :show-inheritance:

    .. autoattribute:: REPLY_CLS

Editing
........

.. autoclass:: EditConfig
    :members: request
    :show-inheritance:

.. autoclass:: DeleteConfig
    :members: request
    :show-inheritance:

.. autoclass:: CopyConfig
    :members: request
    :show-inheritance:

.. autoclass:: Validate
    :members: request
    :show-inheritance:

.. autoclass:: Commit
    :members: request
    :show-inheritance:

.. autoclass:: DiscardChanges
    :members: request
    :show-inheritance:

.. autoclass:: CancelCommit
    :members: request
    :show-inheritance:

Flowmon
........

.. autoclass:: PoweroffMachine
    :members: request
    :show-inheritance:

.. autoclass:: RebootMachine
    :members: request
    :show-inheritance:

Locking
........

.. autoclass:: Lock
    :members: request
    :show-inheritance:

.. autoclass:: Unlock
    :members: request
    :show-inheritance:

Session
........

.. autoclass:: CloseSession
    :members: request
    :show-inheritance:

.. autoclass:: KillSession
    :members: request
    :show-inheritance:

Subscribing
............

.. autoclass:: CreateSubscription
    :members: request
    :show-inheritance:

.. _yang_push:

Dynamic subscriptions and YANG Push
,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,

**Provisional:** these may change in any 0.9.x release.

:rfc:`8639` subscriptions, to an event stream, and :rfc:`8641` (YANG Push) subscriptions, to a datastore. A
session can have several, each with an id. Pass a *callback*, and optionally an *errback*, to have a
subscription's notifications delivered to them, on the session thread; the rest go to
:meth:`~ncclient.manager.Manager.take_notification` as before::

    def on_update(n):                    # on the session thread: return quickly
        print(n.subscription_id, n.kind, n.event_time, n.datastore_ele)

    def on_end(n):                       # subscription-terminated/-suspended, or the session's exception
        print("subscription ended:", n)

    reply = m.establish_subscription(
        on_update, on_end, datastore="operational",
        filter=("xpath", ({"if": "urn:ietf:params:xml:ns:yang:ietf-interfaces"}, "/if:interfaces-state")),
        period=1000)                     # centiseconds; or dampening_period=0 for on-change
    ...
    m.delete_subscription(reply.id)

Subscriptions are lost with the session; see :ref:`disconnect_listener`. IOS XE implements the drafts that
preceded these RFCs, so with ``device_params={'name': 'iosxe'}``, ``establish_subscription`` and
``delete_subscription`` are :class:`ncclient.operations.third_party.iosxe.rpc.EstablishSubscription` and
:class:`ncclient.operations.third_party.iosxe.rpc.DeleteSubscription`, with the signatures of the CiscoDevNet
fork of ncclient.

.. autoclass:: EstablishSubscription
    :members: request
    :show-inheritance:

.. autoclass:: EstablishSubscriptionReply
    :members: id, subscription_id
    :show-inheritance:

.. autoclass:: ModifySubscription
    :members: request
    :show-inheritance:

.. autoclass:: DeleteSubscription
    :members: request
    :show-inheritance:

.. autoclass:: KillSubscription
    :members: request
    :show-inheritance:

The notifications they deliver:

.. autoclass:: ncclient.transport.notify.YangPushNotification
    :members: kind, subscription_id, event_time, datastore_ele, changes_ele, type
    :show-inheritance:

.. autoclass:: ncclient.transport.notify.SubscriptionStateNotification
    :members: kind, subscription_id, event_time, reason
    :show-inheritance:

.. autoclass:: ncclient.transport.notify.YangPushNotificationType
    :members: UNKNOWN, PUSH_UPDATE, PUSH_CHANGE_UPDATE

IOS XE's:

.. autoclass:: ncclient.operations.third_party.iosxe.rpc.EstablishSubscription
    :members: request

.. autoclass:: ncclient.operations.third_party.iosxe.rpc.DeleteSubscription
    :members: request

.. autoclass:: ncclient.operations.third_party.iosxe.rpc.SubscriptionResultReply
    :members: subscription_result, subscription_id, id

Exceptions
----------

.. autoexception:: OperationError
    :show-inheritance:

.. autoexception:: MissingCapabilityError
    :show-inheritance:

.. autoexception:: TimeoutExpiredError
    :show-inheritance:

.. autoexception:: GetDataError
    :show-inheritance:

