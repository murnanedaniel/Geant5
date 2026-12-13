"""Retire byte-identical private extraction trees after their allocations end."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import io
import os
import re
import stat
import subprocess
import sys
import tarfile

BASE = Path('/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra')
STORE = BASE/'submitted'


def sealed(p, expected):
    info = p.lstat()
    assert p.parent == STORE and stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
    assert not info.st_mode & 0o222 and info.st_nlink == 1
    data = p.read_bytes()
    assert sha256(data).hexdigest()==expected
    return data


def plan():
    # Select successful, terminal, one-node jobs of this goal only.
    rows = (BASE/'ledger.md').read_text().splitlines()
    roster = {}
    for prior,line in zip(rows,rows[1:]):
        m=re.match(r'\| (631[0-9]{5}) \| ',line)
        q=re.match(r'Plan .* UTC\. submitted/([a-z0-9_]+-([a-f0-9]{64})\.sbatch) ',prior)
        if not m or not q or int(m[1])<63117400 or 'pending' in line: continue
        assert m[1] not in roster
        roster[m[1]]=q[1],q[2]
    output=subprocess.check_output(['sacct','-XnP','-j',','.join(roster),'-o',
                                    'JobID,User,State,ExitCode,End'],universal_newlines=True)
    result=[]
    for row in output.splitlines():
        j,user,state,code,end=row.split('|')
        if user!='danieltm' or state!='COMPLETED' or code!='0:0' or end=='Unknown': continue
        name,signature=roster[j]
        launcher=sealed(STORE/name,signature).decode()
        match=re.search(r'/frozen-([a-f0-9]{64})-\$SLURM_JOB_ID"',launcher)
        if not match: continue
        tree=BASE/f'frozen-{match[1]}-{j}'
        if tree.is_dir() and not tree.is_symlink():
            result.append(' '.join((j,name,match[1],end)))
    assert len(result)>=20
    data=('\n'.join(result)+'\n').encode()
    digest=sha256(data).hexdigest()
    dest=STORE/('extracts-'+digest+'.txt')
    if not dest.exists():
        with dest.open('xb') as f:
            f.write(data)
        dest.chmod(0o440)
    sealed(dest,digest)
    print(digest,len(result))


def verify(folder, archive, partial=False):
    if partial:
        # Only this exact tree was already verified, then interrupted
        # during unlink. Require hashes again for every remaining name.
        assert folder==BASE/'frozen-c68b5dc18cf179ac18cb79d0047692af0809b488950312945913ab9eb730ead9-63122680'
        log=(BASE/'p3-extracts-63123479.out').read_bytes()
        assert sha256(log).hexdigest()=='364adf9ef5d2e82dfb6a3c22da6b683cc053f9e58e35406810ef5314f3fbc7ea'
        assert log.splitlines()[-2].startswith(b'verified 63122680 ')

    assert folder.parent==BASE and folder.resolve()==folder
    expected={}
    parents={folder}
    aliases={}
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:') as tf:
        for f in tf:
            p=folder/f.name
            assert not f.name.startswith('/') and '..' not in Path(f.name).parts
            assert p not in expected and (f.isfile() or f.islnk())
            if f.islnk():
                ref=folder/f.linkname
                assert ref in expected and p.name==ref.name+'-'+expected[ref]
                aliases[p]=ref
                expected[p]=expected[ref]
            else:
                expected[p]=sha256(tf.extractfile(f).read()).hexdigest()
            parent=p.parent
            while parent!=folder:
                parents.add(parent)
                parent=parent.parent
    files={}
    dirs={}
    for path,ds,names in os.walk(folder,topdown=True,followlinks=False,onerror=abort):
        p=Path(path)
        info=p.lstat()
        assert p in parents and stat.S_ISDIR(info.st_mode) and info.st_uid==os.getuid()
        if partial:
            assert not info.st_mode & 0o022
        else:
            assert not info.st_mode & 0o222
        dirs[p]=info.st_ino
        for sub in ds:
            assert (p/sub) in parents and not (p/sub).is_symlink()
        for name in names:
            item=p/name
            assert item in expected
            meta=item.lstat()
            assert stat.S_ISREG(meta.st_mode) and not meta.st_mode & 0o222
            assert meta.st_uid==os.getuid() and meta.st_dev==info.st_dev
            files[item]=meta
    if partial:
        assert files.keys()<=expected.keys() and dirs.keys()<=parents
    else:
        assert files.keys()==expected.keys() and dirs.keys()==parents
    links=Counter(s.st_ino for s in files.values())
    for item,meta in files.items():
        assert links[meta.st_ino]==meta.st_nlink
        if item in aliases and aliases[item] in files:
            assert files[aliases[item]].st_ino==meta.st_ino
        else:
            assert sha256(item.read_bytes()).hexdigest()==expected[item]
    return files,dirs,len(links)+len(dirs)


def abort(err):
    raise err


def retire(digest,resume=False):
    assert re.fullmatch('[0-9a-f]{64}',digest)
    assert BASE.resolve()==BASE and STORE.resolve()==STORE
    assert not sys.flags.optimize
    data=sealed(STORE/('extracts-'+digest+'.txt'),digest)
    rows=data.decode().splitlines()
    if resume:
        assert digest=='ec5de07755891d5a9d483be3ac41af8ca8f666063491b2cda913b88c14334952'
        assert len(rows)==162
        rows=rows[153:]
        assert rows[0].split()[0]=='63122680'
    total=0
    for row in rows:
        job,launcher,key,end=row.split()
        assert re.fullmatch('631[0-9]{5}',job) and job!=os.environ['SLURM_JOB_ID']
        m=re.fullmatch(r'[a-z0-9_]+-([0-9a-f]{64})\.sbatch',launcher)
        assert m and re.fullmatch('[0-9a-f]{64}',key)
        folder=BASE/f'frozen-{key}-{job}'
        try:
            driver=sealed(STORE/launcher,m[1]).decode()
            assert str(BASE)+'/frozen-'+key+'-$SLURM_JOB_ID"' in driver
            path=STORE/('code-'+key+'.tar')
            assert str(path) in driver
            archive=sealed(path,key)
            files,dirs,count=verify(folder,archive,resume and job=='63122680')
        except (AssertionError,ValueError,OSError,tarfile.TarError) as problem:
            print('preserved',job,key,type(problem).__name__,flush=True)
            continue
        print('verified',job,key,end,len(files),count,flush=True)
        # No recursive deletion. Any extra object or unexpected inode stops
        # retirement. Keep the submission, archive, hashes and all outputs.
        for directory,ino in dirs.items():
            assert directory.lstat().st_ino==ino
            directory.chmod(0o750)
        for file,info in files.items():
            current=file.lstat()
            assert current.st_ino==info.st_ino and current.st_mtime_ns==info.st_mtime_ns
            file.unlink()
        for directory in sorted(dirs,key=lambda k:len(k.parts),reverse=True):
            assert directory.lstat().st_ino==dirs[directory]
            directory.rmdir()
        total+=count
        print('retired',job,key,count,total,flush=True)
    print('inodes',total,flush=True)
    assert total>0


if __name__=='__main__':
    if sys.flags.optimize:
        raise RuntimeError('requires assertions')
    if sys.argv[1:] == ['plan']:
        plan()
    elif len(sys.argv)==3 and sys.argv[1] in ('retire','resume'):
        retire(sys.argv[2],sys.argv[1]=='resume')
    else:
        raise ValueError('expected plan or retire with manifest digest')
