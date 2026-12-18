"""Run the zero-import Wasm prototype in Wasmtime. No game files required."""
import argparse
import struct
from pathlib import Path
import wasmtime as w

DEFAULT=Path(__file__).resolve().parents[1]/'prototype'/'pes2011-startup.wasm'

def main(path):
    config=w.Config();config.consume_fuel=True
    engine=w.Engine(config);mod=w.Module.from_file(engine,path)
    assert not mod.imports
    store=w.Store(engine);store.set_fuel(1_000_000)
    x=w.Instance(store,mod,[]).exports(store);m=x['memory'];state=x['state_offset'].value(store)
    m.write(store,struct.pack('<I',x['initial_sp'].value(store)),state+0x34)
    m.write(store,struct.pack('<I',0x1d3),state+0x40)
    for name,expected in [('start',0x4a000050),('resume',0x4a1d28f0),('run_constructor',0x4a00004c)]:
        found=x[name](store);assert found==expected,(name,found,expected)
        print(f'{name}: {found:#010x}')
    assert struct.unpack('<I',m.read(store,state,state+4))[0]==0xa00
    assert x['heap_used'](store)==0
    print('PASS: zero imports; reached s3eMallocBase(0xa00); no allocation has run.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('wasm',type=Path,nargs='?',default=DEFAULT)
    main(p.parse_args().wasm)
