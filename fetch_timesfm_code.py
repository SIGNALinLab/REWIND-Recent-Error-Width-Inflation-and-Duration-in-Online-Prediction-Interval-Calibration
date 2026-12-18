"""Download the TimesFM inference code that Level B uses from its publisher.

The twelve Python files and the licence file are taken from the public repository
https://github.com/google-research/timesfm at the commit recorded in
environment/timesfm_source.json. Every file is compared with its recorded SHA-256
before it is written to source_code/forecast_inference/vendor/. Existing files are
checked, not replaced. Standard library only.

    python fetch_timesfm_code.py
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENDOR = "source_code/forecast_inference/vendor/"
LICENSE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"


def main():
    record = json.loads((ROOT / "environment" / "timesfm_source.json").read_text(encoding="utf-8"))
    base = record["repository"].replace("https://github.com/", "https://raw.githubusercontent.com/") + "/" + record["commit"] + "/"
    wanted = {name: (base + "src/" + name[len(VENDOR):], item["sha256"]) for name, item in record["files"].items()}
    wanted[record["evaluator_license"]] = (base + "LICENSE", LICENSE_SHA256)
    for name, (address, expected) in sorted(wanted.items()):
        target = ROOT / Path(*name.split("/"))
        if target.is_file():
            data = target.read_bytes()
        else:
            with urllib.request.urlopen(address, timeout=120) as response:
                data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            print("STOP. Different content for", name)
            return 1
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "xb") as stream:
                stream.write(data)
        print("verified", name)
    print("TimesFM code in place:", len(wanted), "files from commit", record["commit"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
