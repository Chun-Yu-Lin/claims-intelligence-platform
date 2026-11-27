import argparse
from pathlib import Path

from synthdata.dataset import write_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic HO-3 water claim packets")
    parser.add_argument("--out", type=Path, default=Path("data/synth/v1"))
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    out = write_dataset(args.out, n=args.n, seed=args.seed)
    print(f"wrote {args.n} claims to {out}")
