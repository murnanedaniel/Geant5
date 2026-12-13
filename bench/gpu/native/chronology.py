"""Verify prediction ancestry and UTC chronology against Slurm accounting."""
import csv
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

groups=[
    ('7e8a49ff','input and packed replay','63101747 63101920 63102215 63102402'),
    ('cce378c7','Celeritas with photonuclear extension','63101994'),
    ('d73cb0b0','Celeritas straight-line check','63102133'),
    ('55361c23','full width and split photons','63102194'),
    ('36b46121','Celeritas standard field control','63102241'),
    ('a2d63fef','activation and warm control','63102599 63102862'),
    ('89c4ac1d','first graph and failure diagnosis','63103241 63103556'),
    ('4eb782e3','return recoil ions','63103730'),
    ('37e4e4fd','live integration and independent gate','63103742 63104132 63104136'),
    ('78538136','censored flight integral','63103856'),
    ('6f311156','restore leading walk','63103922'),
    ('0c6b7c4a','charged fusion','63104020'),
    ('e66c026f','restored bank and stage markers','63104018 63104080'),
    ('d583c54a','last photon segment','63104048'),
    ('84b3f5f7','sixteen events per GPU','63104279'),
    ('27873e91','layer search and deferred rays','63104334'),
    ('b032a21c','matched DD4hep clocks','63104378'),
    ('2ab43515','profiling and interrupted flight continuation','63104406 63104446'),
    ('e06fba23','regrouping and leaf search','63104491'),
    ('89e58b97','arithmetic contraction','63104593 63104600'),
    ('758778ee','device callback links','63104615 63104618'),
    ('9283cea5','photon batching','63104641'),
    ('3c0ca3bb','photon order','63104662'),
    ('cdbfe036','empty callback removal','63104700 63104702'),
    ('327c7776','separate navigation','63104718'),
    ('5c68d7f3','rate reuse','63104728'),
    ('9614805e','larger batch','63104758'),
    ('5a3bc4a0','photon append','63104775'),
    ('13c54fdc','common node clock','63104811'),
    ('2ab5303b','parallel live and larger threshold','63104857 63104859 63104882'),
    ('24a911cb','stock thread count identity','63106059'),
    ('1a07e911','development workload','63105356 63105361'),
    ('81fcc418','second production gate','63105395 63105403'),
    ('e35428b5','interrupted packet and power projection','63105524'),
    ('3c968948','overlapping transfer pipeline','63105972'),
    ('989c2236','worker comparison on production software','63106033 63106053'),
    ('cca3d5ec','tungsten development uncertainty','63106155 63106195 63106267'),
    ('fd40999d','direct contribution readback','63106338 63106341'),
    ('a144a732','conditional photon selection','63106469'),
    ('1c692f18','original charged boundary selection','63106818 63106912'),
    ('52b5a0fb','conditional photon final states','63107032'),
    ('0be6916d','distinct generator bank','63107126'),
    ('7f97db42','corrected angular distribution','63107184'),
    ('19dd37d5','paired Geant4 angles','63107284'),
    ('7f97db42','corrected model readback and gate','63107348 63107353 63107355 63107361'),
    ('7f97db42','corrected model matched engines and transfer controls','63107364 63107369 63107372 63107377 63107414 63107416 63107445'),
    ('0be6916d','distinct event pipeline','63107419'),
    ('d205f4f2','alternate output routing','63107504 63107511'),
    ('c831c48d','larger paired engine comparison','63107609'),
    ('4a1bce54','early submissions','63107708'),
    ('ff85244e','parallel event integrity','63107759 63107770'),
    ('788e84cb','daughter on a boundary','63107896'),
    ('aabd0b55','phased transfers','63107919'),
    ('7e5289ae','outward hand-back','63107968 63107979 63107983'),
    ('db221f3b','full production gate in parallel','63108005 63108010'),
    ('4e938467','balanced groups','63108094'),
    ('0475a67a','full bank file counts','63108188'),
    ('db221f3b','recovered identity and reserved gate','63108297 63108307 63108309'),
    ('353aa46d','independent stream submission','63108389'),
    ('62d9022c','dense charged kernel','63108432'),
    ('693802e8','lossless encoding','63108503'),
    ('34fda69e','full concurrency distinct events','63108548 63108557'),
    ('a6a135ce','conditional Compton and pair directions','63108759'),
    ('d06ffe37','stack rejection witness','63108925'),
    ('6556f0c7','dense launches after separate preflight','63108936'),
    ('22985905','Geant4 stacking range','63109035'),
    ('f0bd6b67','range regression','63109070 63109079'),
    ('2104f543','range corrected readout','63109106 63109128'),
    ('2104f543','range corrected layouts','63109131 63109135'),
    ('90a29a42','independent range test','63109120 63109122'),
    ('4f8ded3e','transposed charged queue','63109228'),
    ('dd6c9003','range comparison output check','63109231'),
    ('0a31c2bd','concurrent graphs and validation','63109331'),
    ('7e9e9e8e','range workload screen','63109404 63109406'),
    ('3b6f8711','late positron regression and development audit','63109476 63109488 63109490'),
    ('07d373d4','independent test after the positron correction','63109497 63109500'),
    ('07d373d4','rest corrected comparison','63109514 63109522'),
    ('07d373d4','fixed work scaling with at-rest correction','63109545'),
    ('0bbd2b52','live worker grouping','63109734 63109754'),
    ('07d373d4','corrected warp queue','63110093'),
    ('22a29315','larger banks and long stream','63110285'),
    ('fede5390','placement cache priority','63110522'),
    ('363c20da','host transfer wait and output comparison','63110886 63110889'),
    ('62850964','concurrent raw and compact schedule','63111467'),
    ('5d517d9c','post-verdict event influence','63111652'),
    ('f8602e2c','development particle categories','63111754'),
    ('b12daf68','birth location and deposit species','63111923'),
    ('bbaee3ef','preserve full truth through suspension','63112018 63112053'),
    ('4f1806f3','combined tiled and compact output','63111275'),
    ('be99c03e','independent full-truth comparison','63112417 63112424'),
    ('9a9b6feb','replication and query controls','63112440'),
    ('9a9b6feb','bank engine concurrency sweep','63112483 63112485'),
    ('280fab44','streamed replay and asynchronous service','63112724 63112725 63112730 63112731'),
    ('d21a68c6','host profiles','63112846 63112851'),
    ('dfeb3c10','official CPU ordering diagnostic','63112873'),
    ('5a9b0500','host index combinations','63113068 63113075'),
    ('e94395ed','interior placement','63113304 63113307'),
    ('c5563334','live scheduling population zero','63113473 63113476'),
    ('5a9b0500','asynchronous response combinations','63113544 63113548'),
    ('d21a68c6','recover cycle sample symbols','63113600'),
    ('496aff70','passive pair encoding and comparison','63113601 63113606'),
    ('d92179b8','long bank collection and control','63113690'),
    ('d4a851cb','physical placement ordinals','63113775 63113778'),
    ('d92179b8','longer matched comparison','63113872 63113879'),
    ('e074ca32','recover scheduling parent','63113979'),
    ('6e276fa4','step storage and touchable replay','63114170 63114175'),
    ('5715e588','raw window diagnostic','63114235'),
    ('807695db','worker device locality','63114262 63114268'),
    ('deaf3acb','particle offset comparison','63114333'),
    ('6f93b786','recover completed host controls','63114363 63114365'),
    ('a59aacb3','long bank with 24 threads','63114383 63114396'),
    ('b4eef5e9','second live scheduling population','63114567 63114569'),
    ('a59aacb3','long bank with 32 threads','63114603 63114607'),
    ('db5428bb','tracker particle identities','63114771'),
    ('84c38d14','synchronous finished daughters','63114915 63114919'),
    ('87a7f4c0','asynchronous checked volumes','63114921 63114926'),
    ('f95ab9a2','fresh delivery','63115107'),
    ('a26c48d8','longer placement input','63115260 63115267'),
    ('8e20d6dc','asynchronous batching','63117449 63117454'),
    ('8e20d6dc','asynchronous passive compression','63117451 63117455'),
    ('997abb28','long placement 32 workers','63117460 63117466'),
    ('997abb28','third evolution population','63117462 63117467'),
    ('997abb28','reverse placement 32 workers','63117477 63117478'),
    ('b7d30ef8','primary shared draws','63117513'),
    ('997abb28','reverse placement 24 workers','63117561 63117562'),
    ('a1a9468a','overlapped delivery populations','63117574'),
    ('649627c8','same vertex pilot','63117595'),
    ('6a139ae1','full CPU and first GPU launch','63117650 63117651 63117688 63117689'),
    ('ee0de0e6','reader compiler changes','63117694 63117697'),
    ('9506738d','early overlapping event requests','63117820 63117825'),
    ('50f4201c','direct GPU columns','63117850'),
    ('6c8543d6','corrected full-node seeds','63117887 63117888'),
    ('8611633d','cooperative grid with staged navigation','63117890'),
    ('508b178b','blind extended primary uniforms','63117932'),
    ('ebd3184b','CPU layout comparison','63117944 63117946 63117948 63117949'),
    ('a16bdc56','serialized CUDA graph creation','63118056'),
    ('6c8543d6','full-event reverse order','63118063 63118067'),
    ('ca57b7ad','concurrent GPU service setup','63118150 63118152'),
    ('7cfca821','1024 full CPU events','63118164 63118166'),
    ('7e1fc9d0','hybrid primary stream pilot','63118257 63118261'),
    ('3e0c71cb','activity profile','63118292'),
]

def run(*args):
    return subprocess.check_output(args,universal_newlines=True,env=dict(os.environ,TZ='UTC')).strip()

def utc(epoch):
    return datetime.utcfromtimestamp(int(epoch)).isoformat()

def write(path):
    jobs=[j for _,_,ids in groups for j in ids.split()]
    lines=run('sacct','-n','-X','-P','-j',','.join(jobs),'-o','JobID,Submit,Start,State').splitlines()
    rows={s[0]:s[1:] for s in (line.split('|') for line in lines)}
    assert len(jobs)==len(set(jobs))==len(rows)
    with path.open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['measurement','prediction','author_utc','commit_utc','job','submit_utc','start_utc','state'])
        for rev,desc,ids in groups:
            subprocess.check_call(['git','merge-base','--is-ancestor',rev,'HEAD'])
            sha,aa,cc=run('git','show','-s','--format=%H %at %ct',rev).split()
            for j in ids.split():
                submit,start,state=rows[j]
                if state=='PENDING' or start=='Unknown':
                    start=''
                assert max(utc(aa),utc(cc))<submit and (not start or submit<=start),(j,utc(cc),submit,start)
                w.writerow([desc,sha,utc(aa),utc(cc),j,submit,start,state])
    print('checked',len(rows),'Slurm submissions')

if __name__=='__main__':
    write(Path(sys.argv[1]))
