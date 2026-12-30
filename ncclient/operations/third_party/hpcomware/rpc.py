from lxml import etree
from ncclient.xml_ import BASE_NS_1_0, new_ele, qualify, sub_ele, validated_element
from ncclient.operations.rpc import RPC


class DisplayCommand(RPC):
    def request(self, cmds):
        """
        Single Execution element is permitted.
        cmds can be a list or single command
        """
        if isinstance(cmds, list):
            cmd = '\n'.join(cmds)
        elif isinstance(cmds, str):
            cmd = cmds
        else:
            raise TypeError("cmds must be a str or a list, not %s" % type(cmds).__name__)

        node = etree.Element(qualify('CLI', BASE_NS_1_0))

        etree.SubElement(node, qualify('Execution',
                                       BASE_NS_1_0)).text = cmd

        return self._request(node)


class ConfigCommand(RPC):
    def request(self, cmds):
        """
        Single Configuration element is permitted.
        cmds can be a list or single command
        commands are pushed to the switch in this method
        """

        if isinstance(cmds, list):
            cmd = '\n'.join(cmds)
        elif isinstance(cmds, str):
            cmd = cmds
        else:
            raise TypeError("cmds must be a str or a list, not %s" % type(cmds).__name__)

        node = etree.Element(qualify('CLI', BASE_NS_1_0))

        etree.SubElement(node, qualify('Configuration',
                                       BASE_NS_1_0)).text = cmd

        return self._request(node)


class Action(RPC):
    def request(self, action=None):
        node = new_ele("action")
        node.append(validated_element(action))
        return self._request(node)


class Save(RPC):
    def request(self, filename=None):
        node = new_ele('save')
        sub_ele(node, 'file').text = filename
        return self._request(node)


class Rollback(RPC):
    def request(self, filename=None):
        node = new_ele('rollback')
        sub_ele(node, 'file').text = filename
        return self._request(node)
