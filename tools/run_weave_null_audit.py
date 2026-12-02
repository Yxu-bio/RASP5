"""Run a research-only conditional trait-null audit on saved project histories."""
import argparse
import signal
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--trait-history", required=True, help="Saved trait_history_set object ID")
    parser.add_argument("--bsm-history", required=True, help="Saved R or Rust BSM object ID")
    parser.add_argument("--state-one", required=True)
    parser.add_argument("--output", required=True, help="New empty audit directory; project is not changed")
    parser.add_argument("--pairs", type=int, default=100)
    parser.add_argument("--replicates", type=int, default=100)
    parser.add_argument("--max-attempts", type=int, default=10000,
                        help="Maximum tip simulations; only monomorphic attempts are rejected and redrawn")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--pair-seed", type=int, default=1)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--simulation-root", choices=("equal", "stationary"), required=True,
                        help="Generative root distribution, distinct from the saved reconstruction prior")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.weave_null_service import WeaveNullService
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_null_config import WeaveNullConfig
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    projects = ProjectService()
    service = WeaveNullService(projects, PhytoolsRunner(root / "engines/R/bin/Rscript.exe", root / "engines/R/site-library"))
    token = CancellationToken()
    previous = signal.signal(signal.SIGINT, lambda *unused: token.cancel())
    try:
        with cancellation_scope(token):
            path = service.analyze(projects.open(args.project),
                WeaveConfig(args.trait_history, args.bsm_history, args.state_one, args.pairs, args.pair_seed),
                WeaveNullConfig(args.replicates, args.seed, args.threads, args.simulation_root, args.max_attempts), args.output,
                lambda done, total, text: print("%d/%d %s" % (done, total, text), flush=True))
            result = service.read(path)
            print("Condition: both tip states; attempts=%d; accepted=%d; rejected=%d" % (
                result["conditioning"]["attempted"], result["conditioning"]["accepted"],
                result["conditioning"]["rejected_monomorphic"]))
            print("%s: %d/%d replicates; S_obs=%s; NOT CALIBRATED; no p value\n%s" % (
                result["status"], result["completed_replicates"], args.replicates, result["observed"]["S"], path))
            return 0 if result["status"] == "completed" else 2
    except AnalysisCancelled as exc:
        print(str(exc), file=sys.stderr)
        return 130
    finally:
        signal.signal(signal.SIGINT, previous)
        token.close()


if __name__ == "__main__":
    sys.exit(main())
