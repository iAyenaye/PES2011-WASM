#!/usr/bin/env python3
"""Check/fetch pinned open-source dependencies and serve only the web directory."""
import argparse, functools, hashlib, http.server, io, pathlib, tarfile, urllib.request

ROOT=pathlib.Path(__file__).resolve().parent
V=ROOT/'web'/'vendor'
DEPS=(
 ('unicorn_arm.js','https://registry.npmjs.org/@alexaltea/unicorn-js/-/unicorn-js-2.1.4.tgz',
  'f071d202289df08859bbfa0abe4cfebc7de44bd92988ab747c55a937cdfa2c9b',
  'package/dist/unicorn_arm.js','13b0852dc0d9bdac7f25728913d57a496feee29b607388ac47d7e3344dec8422'),
 ('lzma-d-min.js','https://registry.npmjs.org/lzma/-/lzma-2.3.2.tgz',
  '8bdab21a2d4f108f85c500fde1a632d0d859eba71f14cc921d60d7c5c99b8f68',
  'package/src/lzma-d-min.js','850305b783d09b71731f6f293d1f1ed58180892ff0e68c73475873b510f753a3'),
)

def sha(data): return hashlib.sha256(data).hexdigest()

def prepare(cache=None):
    V.mkdir(exist_ok=True)
    for out,url,package_sha,member,payload_sha in DEPS:
        p=V/out
        if p.is_file() and sha(p.read_bytes())==payload_sha: continue
        if cache is None:
            print('Fetching '+out+' (open-source dependency)',flush=True)
            with urllib.request.urlopen(url,timeout=30) as r: raw=r.read(12*1024*1024+1)
        else:
            raw=(cache/url.rsplit('/',1)[-1]).read_bytes()
        if sha(raw)!=package_sha: raise ValueError('Dependency archive checksum mismatch: '+out)
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as tar:
            archive_member=tar.extractfile(member)
            if archive_member is None: raise ValueError('Dependency package missing '+member)
            data=archive_member.read()
        if sha(data)!=payload_sha: raise ValueError('Dependency checksum mismatch: '+out)
        tmp=p.with_suffix('.tmp');tmp.write_bytes(data);tmp.replace(p)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--cache',type=pathlib.Path,help='directory with the two pinned npm archives (offline setup)')
    opts=parser.parse_args()
    try:
        prepare(opts.cache)
        if not opts.prepare_only:
            handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT/'web')
            with http.server.ThreadingHTTPServer(('127.0.0.1',opts.port),handler) as http:
                print(f'Open http://127.0.0.1:{http.server_port}/ in your browser. Ctrl+C stops the server.',flush=True)
                http.serve_forever()
    except KeyboardInterrupt: pass
    except (OSError,ValueError) as e: parser.exit(1,'Setup failed: '+str(e)+'\n')

if __name__=='__main__': main()
