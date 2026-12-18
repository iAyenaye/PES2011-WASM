"""Build the translated slice after the first malloc, up to the second call."""
import argparse
import json
from pathlib import Path

from wasmtime import wat2wasm
from first_malloc import extend_wat
from lift_constructor import lift
from reference_image import load_image

ENTRY = 0x4a139cf8


def build_post_malloc(s3e, baseline):
    cfg = json.loads(Path(__file__).with_name('post_malloc_cfg.json').read_text())
    wat = lift(extend_wat(baseline), load_image(s3e), cfg, entry=ENTRY,
               phase=5, export='run_post_malloc', include_helpers=False)
    return wat2wasm(wat)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ('s3e', 'baseline', 'output'):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    args.output.write_bytes(build_post_malloc(args.s3e, args.baseline))
