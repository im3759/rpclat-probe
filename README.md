# rpclat-probe

Probe JSON-RPC endpoints for request latency and block freshness. Each sample
sends `eth_blockNumber` and `eth_chainId`, then reports min, median and p95
latency plus the highest block seen per endpoint.

`endpoints.txt` holds one `name url` pair per line; `#` starts a comment and a
bare URL is labelled with its host.

```
python -m rpclat endpoints.txt --samples 5
```

Add `--db history.sqlite3` to append every run to a sqlite3 table for later
comparison. Runs exit with 1 when no endpoint answered, 2 on bad input.

Tests: `python -m unittest discover -s tests`
