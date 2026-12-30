import unittest

from ncclient.capabilities import Capabilities, Capability, schemes


class TestCapabilities(unittest.TestCase):
    def test_truncated_capability_uri_does_not_raise(self):
        for uri in (
            "urn:ietf:params:netconf:capability:candidate",
            "urn:ietf:params:xml:ns:netconf:capability:candidate",
            "urn:ietf:params:netconf:capability:",
            "urn:ietf:params:netconf:base:",
        ):
            capabilities = Capabilities([uri])
            self.assertNotIn(":candidate", capabilities)
            self.assertNotIn(":base", capabilities)

    def test_truncated_uri_mixed_with_valid_ones(self):
        capabilities = Capabilities([
            "urn:ietf:params:netconf:capability:candidate",
            "urn:ietf:params:netconf:capability:writable-running:1.0",
            "urn:ietf:params:netconf:base:1.0",
        ])
        self.assertIn(":writable-running", capabilities)
        self.assertIn(":base", capabilities)
        self.assertNotIn(":candidate", capabilities)

    def test_well_formed_capability_abbreviations_still_match(self):
        capabilities = Capabilities([
            "urn:ietf:params:netconf:base:1.0",
            "urn:ietf:params:netconf:capability:candidate:1.0",
        ])
        self.assertIn(":base", capabilities)
        self.assertIn(":candidate:1.0", capabilities)

    def test_parameter_value_may_contain_equals_sign(self):
        capability = Capability.from_uri("urn:example:cap?foo=a=b&bar=1")
        self.assertEqual(capability.parameters, {"foo": "a=b", "bar": "1"})

    def test_schemes_without_scheme_parameter(self):
        self.assertEqual(
            schemes("urn:ietf:params:netconf:capability:url:1.0"), []
        )

    def test_schemes_with_other_parameters(self):
        self.assertEqual(
            schemes("urn:example:url?foo=1&scheme=http,ftp"), ["http", "ftp"]
        )
        self.assertEqual(
            schemes("urn:example:url?scheme=http,ftp&foo=1"), ["http", "ftp"]
        )

    def test_add_and_remove(self):
        candidate = "urn:ietf:params:netconf:capability:candidate:1.0"
        capabilities = Capabilities([])
        capabilities.add(candidate)
        self.assertIn(":candidate", capabilities)
        capabilities.remove(candidate)
        self.assertNotIn(":candidate", capabilities)
        self.assertNotIn(candidate, capabilities)
        capabilities.remove(candidate)  # not there: nothing to do

    def test_parameter_without_value_is_logged_and_skipped(self):
        with self.assertLogs("ncclient.capabilities", "ERROR") as logs:
            capability = Capability.from_uri("urn:example:cap?module=foo&revision")
        self.assertEqual(capability.parameters, {"module": "foo"})
        self.assertIn("Invalid parameter 'revision'", logs.output[0])


if __name__ == "__main__":
    unittest.main()
