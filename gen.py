#!/usr/bin/env python3
"""Generate a root module with N terraform_data resources.

Layouts:
  flat     N separate resource blocks in files of 500, in dependency chains of 10
           (each resource reads the previous one's id, so apply has N/10 independent chains)
  foreach  one resource block with for_each over N keys
  modules  20 module calls, each module holding N/20 resource blocks (same chains of 10)

terraform_data is built into both Terraform and OpenTofu, so no provider is downloaded and
nothing outside the machine is called: the benchmark measures the tools' own overhead
(config loading, graph building, state handling), not cloud API latency.

  gen.py <layout> <N> <outdir>
"""
import pathlib
import sys

CHAIN = 10
PER_FILE = 500

HEADER = '''variable "change" {
  type    = number
  default = 0
}

locals {
  tags = {
    owner       = "platform"
    environment = "benchmark"
    cost_centre = "1234"
  }
}
'''


def block(i, prefix=""):
    dep = f"\n    prev = terraform_data.{prefix}r{i - 1}.id" if i % CHAIN else ""
    change = " + var.change" if i == 0 else ""
    return f'''resource "terraform_data" "{prefix}r{i}" {{
  input = {{
    id   = {i}{change}
    name = "resource-{i}"
    tags = local.tags{dep}
  }}
}}
'''


def write_blocks(d, n, header):
    d.mkdir(parents=True, exist_ok=True)
    (d / "main.tf").write_text(header)
    for f in range(0, n, PER_FILE):
        (d / f"r{f // PER_FILE:03d}.tf").write_text("\n".join(block(i) for i in range(f, min(f + PER_FILE, n))))


def main(layout, n, out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if layout == "flat":
        write_blocks(out, n, HEADER)
    elif layout == "foreach":
        # range() is capped at 1,024 elements in Terraform, so the keys are written out as a list.
        keys = ", ".join(str(i) for i in range(n))
        (out / "main.tf").write_text(HEADER + f'''
locals {{
  ids = [{keys}]
}}

resource "terraform_data" "r" {{
  for_each = {{ for i in local.ids : "k${{i}}" => i }}
  input = {{
    id   = each.value + (each.value == 0 ? var.change : 0)
    name = "resource-${{each.value}}"
    tags = local.tags
  }}
}}
''')
    elif layout == "modules":
        mods = 20
        write_blocks(out / "mod", n // mods, HEADER.replace('variable "change"', 'variable "change"', 1))
        calls = "\n".join(f'''module "m{k}" {{
  source = "./mod"
  change = {"var.change" if k == 0 else 0}
}}
''' for k in range(mods))
        (out / "main.tf").write_text('variable "change" {\n  type    = number\n  default = 0\n}\n\n' + calls)
    else:
        sys.exit(f"unknown layout {layout}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
