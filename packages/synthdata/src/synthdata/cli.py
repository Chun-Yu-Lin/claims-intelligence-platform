import argparse
from pathlib import Path

from synthdata.dataset import write_dataset
from synthdata.narratives import DEFAULT_NARRATIVES, load_narratives
from synthdata.photos import DEFAULT_LIBRARY, PhotoLibrary


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic HO-3 water claim packets")
    parser.add_argument("--out", type=Path, default=Path("data/synth/v2"))
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--narratives", type=Path, default=DEFAULT_NARRATIVES)
    parser.add_argument(
        "--template-narratives",
        action="store_true",
        help="use deterministic template text instead of committed narratives",
    )
    parser.add_argument("--photos", type=Path, default=DEFAULT_LIBRARY)
    args = parser.parse_args()
    narratives = None if args.template_narratives else load_narratives(args.narratives)
    out = write_dataset(
        args.out, n=args.n, seed=args.seed, narratives=narratives, photos=PhotoLibrary(args.photos)
    )
    print(f"wrote {args.n} claims to {out}")
