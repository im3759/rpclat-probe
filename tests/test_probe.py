import unittest

from rpclat.probe import (
    Endpoint,
    EndpointReport,
    Sample,
    build_request,
    decode_quantity,
    format_report,
    json_error,
    parse_endpoints,
    percentile,
    summarize,
)


class ParseEndpointsTest(unittest.TestCase):
    def test_named_and_bare_lines(self):
        text = "# local nodes\nmain http://127.0.0.1:8545\nhttp://10.0.0.5:8545\n\n"
        endpoints = parse_endpoints(text)
        self.assertEqual(len(endpoints), 2)
        self.assertEqual(endpoints[0], Endpoint(name="main", url="http://127.0.0.1:8545"))
        self.assertEqual(endpoints[1].name, "10.0.0.5")

    def test_rejects_unknown_scheme(self):
        with self.assertRaises(ValueError):
            parse_endpoints("node ws://127.0.0.1:8546\n")

    def test_rejects_extra_columns(self):
        with self.assertRaises(ValueError):
            parse_endpoints("a b c\n")


class RequestHelpersTest(unittest.TestCase):
    def test_build_request_shape(self):
        payload = build_request("eth_blockNumber", [], 7)
        self.assertEqual(payload["jsonrpc"], "2.0")
        self.assertEqual(payload["id"], 7)
        self.assertEqual(payload["params"], [])

    def test_decode_quantity(self):
        self.assertEqual(decode_quantity({"result": "0x10"}), 16)
        self.assertIsNone(decode_quantity({"result": "nope"}))
        self.assertIsNone(decode_quantity({}))

    def test_json_error(self):
        self.assertEqual(json_error({"error": {"message": "rate limited"}}), "rate limited")
        self.assertEqual(json_error({"error": {}}), "unspecified JSON-RPC error")
        self.assertIsNone(json_error({"result": "0x1"}))


class StatsTest(unittest.TestCase):
    def test_percentile_bounds(self):
        ordered = [1.0, 2.0, 3.0, 4.0]
        self.assertEqual(percentile(ordered, 0), 1.0)
        self.assertEqual(percentile(ordered, 100), 4.0)

    def test_percentile_single_value(self):
        self.assertEqual(percentile([9.5], 95), 9.5)

    def test_percentile_empty(self):
        with self.assertRaises(ValueError):
            percentile([], 50)

    def test_summarize(self):
        stats = summarize([4.0, 1.0, 3.0, 2.0])
        self.assertEqual(stats["min"], 1.0)
        self.assertEqual(stats["max"], 4.0)
        self.assertEqual(stats["median"], 2.5)
        self.assertEqual(summarize([]), {})


class ReportTest(unittest.TestCase):
    def test_head_block_and_staleness(self):
        report = EndpointReport(endpoint=Endpoint("main", "http://127.0.0.1:8545"))
        report.samples.append(Sample(latency_ms=12.0, block_number=100))
        report.samples.append(Sample(latency_ms=14.0, block_number=100))
        self.assertEqual(report.head_block, 100)
        self.assertTrue(report.stale)
        self.assertEqual(report.failures, 0)

    def test_failures_are_counted(self):
        report = EndpointReport(endpoint=Endpoint("backup", "http://10.0.0.5:8545"))
        report.samples.append(Sample(latency_ms=1.0, error="timeout"))
        report.samples.append(Sample(latency_ms=2.0, block_number=5))
        self.assertEqual(report.failures, 1)
        self.assertEqual(report.ok_latencies, [2.0])

    def test_format_report_contains_header(self):
        report = EndpointReport(endpoint=Endpoint("main", "http://127.0.0.1:8545"))
        report.samples.append(Sample(latency_ms=11.5, block_number=42))
        text = format_report([report])
        self.assertIn("median", text)
        self.assertIn("42", text)


if __name__ == "__main__":
    unittest.main()
