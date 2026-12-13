"""Hash retained phase 3 outputs under known per-job trees without following links."""
import concurrent.futures
import csv
import hashlib
from pathlib import Path
import sys

def digest(path):
    sha=hashlib.sha256()
    stat=path.stat()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1<<20),b''):
            sha.update(chunk)
    end=path.stat()
    assert (stat.st_size,stat.st_mtime_ns)==(end.st_size,end.st_mtime_ns)
    return sha.hexdigest(),str(path),stat.st_size

def retained():
    # Only the completed jobs named here. Each path is inside the Astra root.
    for pattern in ('build-63107208*','build-63107212*','build-63107410','build-63107502*',
                    'build-63107702*','build-63107918*','build-63108086','build-63108388',
                    'build-63108430','build-63108502','build-63108645','build-63104590-*'):
        for folder in Path('.').glob(pattern):
            yield folder/'replay'
    for j in (63107208,63107599,63107739,63107885,63107964,63108541):
        for folder in Path('.').glob(f'link-{j}*'):
            if folder.is_dir():
                yield from (folder/'lib').glob('*.so')
    for j in (63107372,63107377,63107445,63107504,63107511,63107708,63107919,63108094):
        root=Path(f'p3-scale-{j}')
        yield root/'smoke'
        yield from root.glob('*/smoke')
    for j in (63107609,63107896):
        for folder in Path(f'p3-paired-{j}/distinct').glob('*/w00?'):
            yield folder/'edm4hep.root'
            yield from folder.glob('contributions-*.bin')
    for folder in Path('pool-63107348/smoke').glob('w00?'):
        yield folder/'edm4hep.root'
        yield from folder.glob('contributions-*.bin')
    for j in (63101994,63102133):
        for folder in Path(f'p3-celer-{j}').glob('w?'):
            yield folder/'edm4hep.root'
    for d in ('p3-replay-63101920','p3-replay-63102194','p3-replay-63102402'):
        yield Path(d)/'smoke'

def run(dest):
    paths=sorted({p for p in retained() if p.is_file() and not p.is_symlink() and p.stat().st_size>1000000})
    with concurrent.futures.ThreadPoolExecutor(8) as workers:
        report=list(workers.map(digest,paths))
    with (dest/'retained.sha256').open('x') as out:
        for sha,name,_ in report:
            print(sha+'  '+name,file=out)
    with (dest/'sizes.csv').open('x',newline='') as out:
        w=csv.writer(out,lineterminator='\n')
        w.writerow(['path','bytes'])
        for _,name,size in report:
            w.writerow([name,size])
    assert len(report)>0
    print('files',len(report),'bytes',sum(r[2] for r in report))

if __name__=='__main__':
    run(Path(sys.argv[1]))
