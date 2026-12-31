"""Run after installing the source project with its adapter extra."""
import argparse
from resolv_edge.cli import main

parser = argparse.ArgumentParser()
parser.add_argument("--adapter", required=True)
parser.add_argument("--message", default="I want to return the shoes.")
parser.add_argument("--offline", action="store_true")
args = parser.parse_args()
command = ["infer", "--backend", "adapter", "--adapter", args.adapter, "--message", args.message]
if args.offline:
    command.append("--offline")
raise SystemExit(main(command))
