#! /usr/bin/env python
#
# Work with a transformed reply as an lxml element. With a device handler that
# transforms replies, such as the Junos handler, which strips their namespaces,
# operations return an NCElement. Its root is the transformed reply itself, so
# code that takes an lxml element can use it without the cost of serializing
# and reparsing it, as to_ele(reply.data_xml) would. For brevity and clarity
# of the examples, we omit proper exception handling.
#
# $ ./nc15.py host username password

import logging
import sys
import warnings

warnings.simplefilter("ignore", DeprecationWarning)
from ncclient import manager


def interfaces_up(root):
    # Any code that takes an lxml element. The namespaces are gone, so plain
    # tag names match. Junos pads some text with newlines, hence strip().
    for interface in root.iter("physical-interface"):
        if interface.findtext("oper-status", "").strip() == "up":
            yield interface.findtext("name").strip()


def demo(host, user, password):
    with manager.connect(host=host, port=830, username=user, password=password,
                         hostkey_verify=False, device_params={"name": "junos"}) as m:
        reply = m.rpc("<get-interface-information><terse/></get-interface-information>")
        # reply.root is live: find() and xpath() search the same element.
        for name in interfaces_up(reply.root):
            print(name)


if __name__ == '__main__':
    LOG_FORMAT = '%(asctime)s %(levelname)s %(message)s'
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format=LOG_FORMAT)
    demo(sys.argv[1], sys.argv[2], sys.argv[3])
