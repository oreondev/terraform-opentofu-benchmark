# Terraform vs OpenTofu scale benchmark

Times Terraform and OpenTofu on the same configurations, from 1,000 to 20,000 resources, with local and S3 state.

Write-up: [Terraform vs OpenTofu at 20,000 resources](https://oreonit.com/terraform-vs-opentofu-performance-benchmark/)

## Results (30 November 2026)

Terraform 1.17.2 and OpenTofu 1.13.11 on an AMD Ryzen 7 PRO 5850U (16 threads, 37 GB memory). Median wall time in seconds of 3 runs, except where noted.

### S3 state (LocalStack 4.12 on the same machine)

| Layout | Resources | Create from empty (Terraform / OpenTofu) | Plan, no changes | Apply, one change |
|---|---|---|---|---|
| flat | 1,000 | 3.4 / 2.1 | 1.3 / 1.3 | 1.7 / 1.8 |
| flat | 5,000 | 44.8 / 12.6 | 8.1 / 7.0 | 9.1 / 7.4 |
| flat | 10,000 | 175.6 / 36.0 | 16.4 / 16.4 | 22.8 / 18.6 |
| flat | 20,000 | 599.0 / 96.7 | 39.3 / 40.0 | 46.9 / 43.8 |
| modules | 10,000 | 139.5 / 28.6 | 14.6 / 14.2 | 19.7 / 16.4 |
| for_each | 10,000 | 1,064.4 / 1,077.4 | 635.6 / 600.2 | 610.7 / 603.3 |

### Local state

| Layout | Resources | Create from empty (Terraform / OpenTofu) |
|---|---|---|
| flat | 1,000 | 34.9 / 1.7 |
| flat | 5,000 | 886.6 / 12.8 (OpenTofu: 2 runs) |

All raw rows, including CPU time, peak memory and state size, are in [results.csv](results.csv). `python3 summarize.py` prints the medians for every step.

## What it shows

- Plans and small applies take about the same time on both tools.
- Creating many resources in one run is slower on Terraform, and the gap grows with the square of the resource count. After every resource, Terraform passes the whole state to `WriteState`, which deep-copies it ([hook_state.go](https://github.com/hashicorp/terraform/blob/v1.17.2/internal/backend/local/hook_state.go), [remote/state.go](https://github.com/hashicorp/terraform/blob/v1.17.2/internal/states/remote/state.go)); with local state the file is also rewritten each time. OpenTofu applies a small change in place ([hook_state.go](https://github.com/opentofu/opentofu/blob/v1.13.11/internal/backend/local/hook_state.go)).
- A single `for_each` with thousands of instances is slow on both tools.

## Layouts

`gen.py` writes a root module of `terraform_data` resources, which are built into both tools: no provider download, no cloud API calls. The times measure the tools themselves.

- `flat`: N resource blocks in files of 500, in dependency chains of 10.
- `modules`: 20 module calls, each with N/20 resource blocks in the same chains.
- `foreach`: one resource with `for_each` over N keys.

## Running it

Requirements: Python 3, GNU time at `/usr/bin/time`, Terraform and OpenTofu on `PATH` (or set `TERRAFORM` and `TOFU`), and for S3 the AWS CLI.

```bash
# Local state
python3 run.py flat 1000 3          # layout, resources, repetitions
./run-local.sh

# S3 state against LocalStack
docker run -d --rm --name bench-s3 -p 127.0.0.1:4601:4566 -e SERVICES=s3 localstack/localstack:4.12
AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test \
  aws --region eu-west-2 --endpoint-url http://localhost:4601 s3 mb s3://bench-state
./run-s3.sh                          # BENCH_BACKEND=s3, S3_ENDPOINT=http://localhost:4601
```

Each repetition runs, for each tool (order alternated per repetition): `init` (first repetition only), apply from empty state, plan with refresh, plan with `-refresh=false`, and an apply that changes one resource. Every step is checked: the create must add exactly N resources, no-change plans must exit 0 with `-detailed-exitcode`, and the last apply must change exactly one resource. Results are appended to `results.csv`.

Large runs take hours: the flat 20,000 and for_each 10,000 cases take 10 to 20 minutes per create on Terraform.

## Licence

Apache 2.0. Maintained by [Oreon IT](https://oreonit.com).
