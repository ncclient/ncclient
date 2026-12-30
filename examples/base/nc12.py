#! /usr/bin/env python
#
# Keep NETCONF sessions to the servers passed on the command line open,
# and reconnect when one is closed unexpectedly, e.g. by the server or
# by a network failure. A SessionDisconnectListener is told about the
# disconnect on the ncclient session thread; it only puts the event on
# a queue, and the main thread reconnects. For brevity and clarity of
# the examples, we omit proper exception handling.
#
# $ ./nc12.py username password host [host ...]

import logging
import queue
import sys
import time
import warnings

warnings.simplefilter("ignore", DeprecationWarning)
from ncclient import manager
from ncclient.transport import SessionDisconnectListener

log = logging.getLogger("nc12")
events = queue.Queue()


class Disconnected(SessionDisconnectListener):

    def __init__(self, host):
        self.host = host

    def callback(self, ex):
        # Called on the ncclient session thread: hand the event over
        # and return. Don't reconnect from here.
        events.put((self.host, ex))


def open_session(host, user, password):
    delay = 1
    while True:
        try:
            m = manager.connect(host=host, port=830,
                                username=user, password=password,
                                disconnect_listener=Disconnected(host))
            # Without traffic a dead network is only noticed on the next
            # request; SSH keepalives notice it on an idle session too.
            m.session().transport.set_keepalive(30)
            log.info("%s: connected, session-id %s", host, m.session_id)
            return m
        except Exception as e:
            log.warning("%s: connect failed (%r), retrying in %ss", host, e, delay)
            time.sleep(delay)
            delay = min(delay * 2, 60)


def demo(user, password, hosts):
    sessions = {host: open_session(host, user, password) for host in hosts}
    try:
        while True:
            host, ex = events.get()
            # The old session is already closed: sessions[host].connected
            # is False, and its pending RPCs have failed with ex. Locks,
            # candidate changes and subscriptions went with it.
            log.warning("%s: session closed unexpectedly (%r), reconnecting", host, ex)
            sessions[host] = open_session(host, user, password)
    except KeyboardInterrupt:
        pass
    finally:
        for m in sessions.values():
            if m.connected:
                m.close_session()  # a client close: no disconnect event


if __name__ == '__main__':
    LOG_FORMAT = '%(asctime)s %(levelname)s %(message)s'
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format=LOG_FORMAT)
    demo(sys.argv[1], sys.argv[2], sys.argv[3:])
