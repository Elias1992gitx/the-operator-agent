"""Command line entry point."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRIES = ("owner", "products", "agents")


def registry_counts(root: Path = ROOT) -> dict[str, int]:
    """Count the entries in each registry."""
    return {
        name: len(list((root / "registries" / name).glob("*.yaml")))
        for name in REGISTRIES
    }


def serve() -> None:
    import anyio

    from operator_agent import config
    from operator_agent.agents.operator import Operator
    from operator_agent.channels import relay
    from operator_agent.runtime.frontdoor import FrontDoor
    from operator_agent.runtime.store import Store

    if not (config.RELAY_URL and config.RELAY_KEY):
        raise SystemExit("Set SIMHOURS_RELAY_URL and SIMHOURS_RELAY_KEY in .env (see .env.example).")
    try:
        anyio.run(relay.serve, FrontDoor(Store(str(Path(config.WORKDIR) / "state.db")), Operator(), start_event=True))
    except KeyboardInterrupt:
        print("stopped")


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="operator-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show how many registry entries exist")
    commands.add_parser("serve", help="connect to Sim Hours and answer its calls")
    week = commands.add_parser("week", help="run our own four-week sales week in the sandbox market (uses paid models)")
    week.add_argument("--folder", default="workspace/week", help="where the run is kept; an older run there is deleted")
    args = parser.parse_args(argv)
    if args.command == "serve":
        serve()
        return
    if args.command == "week":
        from operator_agent.sandbox.week import run as run_week

        run_week(Path(args.folder))
        return
    for name, count in registry_counts().items():
        print(f"{name}: {count}")
