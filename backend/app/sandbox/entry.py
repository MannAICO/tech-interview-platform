"""Entry point inside the throw-away sandbox container: JSON job on stdin, JSON result on stdout."""

import json
import sys

from .runner import TestCase, protect_current_process, run_batch


def main() -> None:
    protect_current_process()            # code running as nobody can't read this process through /proc
    job = json.load(sys.stdin)
    tests = [TestCase(**t) for t in job["tests"]]
    result = run_batch(job["code"], job["language"], tests, job["time_limit_ms"], job["memory_mb"])
    sys.stdout.write(json.dumps(result.to_dict()))


if __name__ == "__main__":
    main()
