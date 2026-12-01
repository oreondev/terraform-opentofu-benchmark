#!/usr/bin/env python3
"""Run the Terraform vs OpenTofu scale benchmark and append results to results.csv.

  run.py <layout> <N> [reps] [extra apply args...]

For each repetition and each tool (order alternates per repetition so background noise hits both):
  init (first repetition only), apply from empty state, plan with no changes (refresh on),
  plan -refresh=false, apply after changing one resource.
Wall time, peak memory (max RSS) and CPU time come from /usr/bin/time. Every step is checked:
a no-change plan must exit 0, the one-change apply must report exactly one change.
"""
import csv
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
TOOLS = {
    "terraform": os.environ.get("TERRAFORM", "terraform"),
    "opentofu": os.environ.get("TOFU", "tofu"),
}
ENV = dict(os.environ, TF_IN_AUTOMATION="1", CHECKPOINT_DISABLE="1", TF_CLI_ARGS="-no-color",
           AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test")
BACKEND = os.environ.get("BENCH_BACKEND", "local")  # local | s3 (S3-compatible endpoint at S3_ENDPOINT, e.g. LocalStack)
S3_ENDPOINT = os.environ.get("S3_ENDPOINT", "http://localhost:4601")


def s3_backend(key):
    return f'''terraform {{
  backend "s3" {{
    bucket                      = "bench-state"
    key                         = "{key}"
    region                      = "eu-west-2"
    use_lockfile                = true
    use_path_style              = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    endpoints = {{ s3 = "{S3_ENDPOINT}" }}
  }}
}}
'''


def s3_delete(key):
    subprocess.run(["aws", "--region", "eu-west-2", "--endpoint-url", S3_ENDPOINT, "s3", "rm", f"s3://bench-state/{key}"],
                   env=ENV, capture_output=True)


def s3_size(key):
    p = subprocess.run(["aws", "--region", "eu-west-2", "--endpoint-url", S3_ENDPOINT, "s3api", "head-object",
                        "--bucket", "bench-state", "--key", key, "--query", "ContentLength"], env=ENV, capture_output=True, text=True)
    return p.stdout.strip()


def version(tool):
    out = subprocess.run([TOOLS[tool], "version"], capture_output=True, text=True, env=ENV).stdout
    return out.split()[1]


def timed(tool, args, cwd, ok_codes=(0,)):
    cmd = ["/usr/bin/time", "-f", "TIME %e %M %U %S", TOOLS[tool], *args]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=ENV)
    m = re.search(r"TIME ([\d.]+) (\d+) ([\d.]+) ([\d.]+)", p.stderr)
    if p.returncode not in ok_codes or not m:
        sys.exit(f"{tool} {' '.join(args)} failed ({p.returncode}) in {cwd}:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    return p, float(m[1]), int(m[2]), float(m[3]), float(m[4])


def main():
    layout, n = sys.argv[1], int(sys.argv[2])
    reps = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    extra = sys.argv[4:]
    variant = (" ".join(extra) or "default") + ("" if BACKEND == "local" else f" backend={BACKEND}")
    src = HERE / "work" / f"{layout}-{n}" / "src"
    if not src.exists():
        subprocess.run([sys.executable, str(HERE / "gen.py"), layout, str(n), str(src)], check=True)
    out = HERE / "results.csv"
    new = not out.exists()
    with out.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["timestamp", "tool", "version", "layout", "resources", "variant", "rep", "step",
                        "wall_s", "max_rss_kb", "user_s", "sys_s", "state_bytes"])
        for rep in range(1, reps + 1):
            order = list(TOOLS) if rep % 2 else list(reversed(TOOLS))
            for tool in order:
                d = HERE / "work" / f"{layout}-{n}-{BACKEND}" / tool
                key = f"{layout}-{n}/{tool}.tfstate"
                if rep == 1:
                    shutil.rmtree(d, ignore_errors=True)
                    shutil.copytree(src, d)
                    if BACKEND == "s3":
                        (d / "backend.tf").write_text(s3_backend(key))
                for f in d.glob("terraform.tfstate*"):
                    f.unlink()
                if BACKEND == "s3":
                    s3_delete(key)

                def row(step, r, state=""):
                    w.writerow([time.strftime("%Y-%m-%dT%H:%M:%S"), tool, version(tool), layout, n, variant, rep,
                                step, r[1], r[2], r[3], r[4], state])
                    fh.flush()
                    print(f"{layout} {n} {variant} rep{rep} {tool:9} {step:18} {r[1]:8.2f}s {r[2] / 1024:8.0f} MB", flush=True)

                if rep == 1:
                    row("init", timed(tool, ["init", "-input=false"], d))
                r = timed(tool, ["apply", "-auto-approve", "-input=false", *extra], d)
                if f"{n} added, 0 changed" not in r[0].stdout:
                    sys.exit(f"{tool}: create did not add {n} resources:\n{r[0].stdout[-500:]}")
                row("apply_create", r, (d / "terraform.tfstate").stat().st_size if BACKEND == "local" else s3_size(key))
                row("plan_noop_refresh", timed(tool, ["plan", "-input=false", "-detailed-exitcode"], d))
                row("plan_noop_norefresh", timed(tool, ["plan", "-input=false", "-refresh=false", "-detailed-exitcode"], d))
                r = timed(tool, ["apply", "-auto-approve", "-input=false", "-var", "change=1", *extra], d)
                if "0 added, 1 changed, 0 destroyed" not in r[0].stdout:
                    sys.exit(f"{tool}: one-change apply did not change exactly one resource:\n{r[0].stdout[-500:]}")
                row("apply_one_change", r)


if __name__ == "__main__":
    main()
