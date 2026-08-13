"""rpclat: JSON-RPC latency and block freshness probe."""

from .probe import Endpoint, EndpointReport, parse_endpoints, probe_endpoint

__all__ = ["Endpoint", "EndpointReport", "parse_endpoints", "probe_endpoint"]
__version__ = "0.1.0"
