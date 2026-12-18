"""Rebuild the continuation from the pinned upstream WAT and local S3E."""
import argparse
import hashlib
import json
from pathlib import Path

from wasmtime import Engine, Module, wat2wasm
from lift_constructor import lift
from reference_image import load_image

HERE=Path(__file__).resolve().parent

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def build(s3e, destination):
    old=(HERE/'startup.upstream.wat').read_bytes()
    if sha(old) != 'f30437f9a5c9e4d45940f99164393616e37aae2fbdcf90ca8af6933b6acbbfb3':
        raise ValueError('unexpected upstream baseline')
    # Separate the upstream registered callback slots from heap metadata.
    heap, rest=old.decode().split(' (func $ld',1)
    fixed=heap.replace('0x250050','0x250058').replace('0x250054','0x25005c')+' (func $ld'+rest
    cfg=json.loads((HERE/'constructor_cfg.json').read_text())
    wat=lift(fixed,load_image(s3e),cfg).encode()
    wasm=bytes(wat2wasm(wat))
    module=Module(Engine(),wasm)
    if module.imports: raise ValueError('expected a zero-import module')
    destination.mkdir(parents=True,exist_ok=True)
    files={'pes2011-startup.wat':wat,'pes2011-startup.wasm':wasm}
    for name,blob in files.items(): (destination/name).write_bytes(blob)
    (destination/'SHA256SUMS.txt').write_text(''.join(f'{sha(blob)}  {name}\n' for name,blob in files.items()))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('s3e',type=Path)
    parser.add_argument('--out',type=Path,default=HERE.parent/'prototype')
    args=parser.parse_args();build(args.s3e,args.out)
