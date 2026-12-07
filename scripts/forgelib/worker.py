"""Persistent evaluation worker: reads one JSON job per line on stdin, answers with a tagged JSON line.

Keeping the process alive avoids re-importing CadQuery (~5 s) for every design point, and lets the
optimiser kill a worker that hangs inside the mesher without losing the run.
"""
import json
import sys

PREFIX = "@@RESULT@@"


def main():
    real = sys.stdout
    sys.stdout = sys.stderr                      # stray prints must not corrupt the protocol
    from .evaluate import evaluate
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        job = json.loads(line)
        try:
            res = evaluate(job["design"], job.get("params"), out_dir=job.get("out"), h_scale=job.get("h_scale", 1.0),
                           keep_fields=bool(job.get("render")), export=bool(job.get("out")),
                           max_tets=job.get("max_tets", 12000), tet_limit=job.get("tet_limit"))
            if job.get("render") and res.get("ok") and job.get("out"):
                try:
                    from .render import render_result
                    res["files"].update(render_result(res, job["out"]))
                except Exception as exc:  # noqa: BLE001 - pictures are optional, numbers are not
                    res["warnings"].append("rendering failed: %s: %s" % (type(exc).__name__, exc))
        except Exception as exc:  # noqa: BLE001
            res = {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc), "metrics": {}}
        slim = {k: v for k, v in res.items() if not k.startswith("_")}
        real.write(PREFIX + json.dumps(slim, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)) + "\n")
        real.flush()


if __name__ == "__main__":
    main()
