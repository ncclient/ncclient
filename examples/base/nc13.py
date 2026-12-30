#! /usr/bin/env python
#
# Subscribe to a server's interfaces with YANG Push (RFC 8641), print
# each update as it arrives, and delete the subscription on Ctrl-C. The
# callbacks run on the ncclient session thread, so they only print; an
# application would hand the notifications to its own thread, e.g. on a
# queue. For brevity and clarity of the examples, we omit proper
# exception handling.
#
# $ ./nc13.py host username password            # periodic, every 10s
# $ ./nc13.py host username password on-change  # on-change

import logging
import sys
import threading
import warnings

warnings.simplefilter("ignore", DeprecationWarning)
from lxml import etree
from ncclient import manager

log = logging.getLogger("nc13")
IF = {"if": "urn:ietf:params:xml:ns:yang:ietf-interfaces"}
ended = threading.Event()


def update(n):
    # A YangPushNotification: push-update, or push-change-update for
    # on-change, or a SubscriptionStateNotification such as
    # subscription-completed.
    log.info("subscription %s: %s at %s", n.subscription_id, n.kind, n.event_time)
    if n.kind == "push-update":
        data = n.datastore_ele
    elif n.kind == "push-change-update":
        data = n.changes_ele  # a YANG Patch (RFC 8072)
    else:
        data = None
    if data is not None:
        print(etree.tostring(data, pretty_print=True).decode())


def error(n):
    # A subscription-terminated or -suspended notification, or the
    # exception if the session was closed unexpectedly.
    log.warning("subscription ended: %s", getattr(n, "reason", None) or repr(n))
    ended.set()


def demo(host, user, password, on_change=False):
    with manager.connect(host=host, port=830, username=user, password=password,
                         hostkey_verify=False) as m:
        trigger = {"dampening_period": 0, "sync_on_start": True} if on_change else {"period": 1000}
        reply = m.establish_subscription(update, error, datastore="running",
                                         filter=("xpath", (IF, "/if:interfaces")), **trigger)
        log.info("subscription %s established", reply.id)
        try:
            while not ended.wait(1):  # with a timeout, so Ctrl-C works on Windows too
                pass
        except KeyboardInterrupt:
            m.delete_subscription(reply.id)
            log.info("subscription %s deleted", reply.id)


if __name__ == '__main__':
    LOG_FORMAT = '%(asctime)s %(levelname)s %(message)s'
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format=LOG_FORMAT)
    demo(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:] == ["on-change"])
