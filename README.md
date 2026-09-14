# rpclat

Probe a list of JSON-RPC endpoints, record round-trip latency for every
sample, and compare block heights so stale nodes stand out in the output.

## Quick start

```
git clone https://github.com/k-mansur/rpclat
cd rpclat
python -m rpclat endpoints.txt --samples 5
```

`endpoints.txt` holds one `<name> <url>` pair per line. Blank lines and lines
starting with `#` are skipped.

```
local    http://localhost:8545
backup   http://localhost:8546
```

## Flags

| flag | default | meaning |
| --- | --- | --- |
| `endpoints` | required | path to the endpoint list |
| `--samples N` | 5 | requests sent to every endpoint |
| `--timeout S` | 5.0 | per-request timeout in seconds |
| `--db PATH` | off | append results to a sqlite file |
| `--json` | off | emit a JSON report instead of a table |

## Sample output

```
endpoint             ok  fail    p50 ms    max ms        head   lag
local                 5     0      12.4      18.9    18342110     0
backup                5     0      41.7      96.2    18342108     2
```

`lag` is the distance from the best head seen in the run, so the endpoint with
the newest block always reports 0.

## Exit codes

- `0` at least one endpoint answered
- `1` every endpoint failed
- `2` bad arguments or an unreadable endpoint file

## Stored runs

`--db runs.db` appends one row per endpoint per run: timestamp, sample and
failure counts, median and max latency, head block, and lag.

```
sqlite3 runs.db "select endpoint, p50_ms, lag from probe_runs order by id desc limit 5"
```

## Tests

```
python -m unittest discover -s tests -v
```
