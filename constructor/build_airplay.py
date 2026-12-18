"""Build the pinned native Airplay startup slice. Not a playable game build."""
import argparse, hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from wasmtime import Engine, Module, wat2wasm
from airplay_reference import load_runtime, trace
from build import build as build_constructor
from check_airplay import compare
from lift_airplay import lift
from reference_image import load_image
ROOT=Path(__file__).resolve().parent.parent
def build(s3e,lib,out,check=False):
 image,runtime=load_image(s3e),load_runtime(lib); cfg=trace(image,runtime)
 with TemporaryDirectory() as temp:
  build_constructor(s3e,Path(temp)); upstream=(Path(temp)/'pes2011-startup.wat').read_text(encoding='utf-8')
 text=lift(upstream,image,runtime,cfg); wasm=bytes(wat2wasm(text))
 if Module(Engine(),wasm).imports: raise ValueError('Unexpected host imports')
 if check: compare(wasm,image,runtime)
 out.mkdir(parents=True,exist_ok=True)
 files={'pes2011-airplay.wat':text.encode(),'pes2011-airplay.wasm':wasm}
 for name,blob in files.items(): (out/name).write_bytes(blob)
 (out/'SHA256SUMS.txt').write_text(''.join(f'{hashlib.sha256(blob).hexdigest()}  {name}\n' for name,blob in files.items()),encoding='utf-8')
 print(f"Built {len(wasm):,} bytes native Wasm; {len(cfg['instructions']):,} lifted addresses; unsupported service at {cfg['stop']:#x}.")
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('s3e',type=Path);p.add_argument('lib',type=Path);p.add_argument('--out',type=Path,default=ROOT/'local-build'/'airplay');p.add_argument('--check',action='store_true');a=p.parse_args();build(a.s3e,a.lib,a.out,a.check)
