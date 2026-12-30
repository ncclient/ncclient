#! /usr/bin/env python
#
# Connect to a device that sends ISO-8859-1 (Latin-1) instead of the UTF-8
# that RFC 6241 requires, by overriding how its device handler decodes the
# messages it receives. The handler is provided on demand: a class passed as
# device_params={'handler': ...}, rather than one of ncclient's named
# handlers. Messages declared as ISO-8859-1 are decoded as such; anything
# else must be UTF-8, as by default. For brevity and clarity of the examples,
# we omit proper exception handling.
#
# $ ./nc14.py host username password

import codecs
import logging
import re
import sys
import warnings

warnings.simplefilter("ignore", DeprecationWarning)
from ncclient import manager
from ncclient.devices.default import DefaultDeviceHandler

log = logging.getLogger("nc14")

# The encoding named in a message's XML declaration, read from its bytes
DECLARED = re.compile(rb'\s*<\?xml\s[^>]*?encoding\s*=\s*["\']([A-Za-z][\w.-]*)["\']')
LATIN_1 = codecs.lookup("ISO-8859-1").name


class Latin1DeviceHandler(DefaultDeviceHandler):
    # To keep a built-in handler's other behaviour, subclass it instead, e.g.
    # ncclient.devices.iosxe.IosxeDeviceHandler.

    def decode_message(self, data):
        # Called with the bytes of every message received: the hello, replies
        # and notifications. Return a str; its XML declaration no longer
        # matters. Raise to reject the message: the RPC it answers then fails
        # with that exception, and the session carries on.
        #
        # Other choices: data.decode("UTF-8", errors="replace") for a device
        # with invalid bytes in free text, such as interface descriptions.
        match = DECLARED.match(data)
        if match:
            try:
                declared = codecs.lookup(match.group(1).decode("ascii")).name
            except LookupError:
                declared = None
            if declared == LATIN_1:
                log.debug("decoding a message declared as %s", match.group(1).decode())
                return data.decode(LATIN_1)
        return super().decode_message(data)  # strict UTF-8


def demo(host, user, password):
    with manager.connect(host=host, port=830, username=user, password=password,
                         hostkey_verify=False,
                         device_params={"handler": Latin1DeviceHandler}) as m:
        print(m.get_config(source="running").data_xml)


if __name__ == '__main__':
    LOG_FORMAT = '%(asctime)s %(levelname)s %(message)s'
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format=LOG_FORMAT)
    demo(sys.argv[1], sys.argv[2], sys.argv[3])
