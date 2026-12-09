import uproot,sys,collections
for f in sys.argv[1:]:
    u=uproot.open(f); t=u['events']; n=t.num_entries; rows=[]; 
    for b in t.keys(recursive=True):
        br=t[b]
        if len(br.branches): continue
        rows.append((br.compressed_bytes,br.uncompressed_bytes,b))
    tot=sum(r[0] for r in rows); unc=sum(r[1] for r in rows)
    print(f.split('/')[-1],'entries',n,'compressed %.2f MB/ev uncompressed %.2f'%(tot/n/1e6,unc/n/1e6),'algo',u.file.compression)
    g=collections.Counter()
    for z,uu,b in rows: g[b.split('/')[0].split('.')[0]]+=z
    for k,v in g.most_common(14): print('   %-44s %.3f MB/ev'%(k,v/n/1e6))
