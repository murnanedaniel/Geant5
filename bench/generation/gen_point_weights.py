#!/usr/bin/env python3
"""Weight the iterations of the second grid step of MC@NLO by their number of points (the change of MadGraph7 pull request 555).

    gen_point_weights.py <process dir>

MadGraph 3.5 weights every iteration by the inverse of its own error. An iteration without the rare large weights has a small value and a
small error, so it counts too much and the stored cross-section is too low. In the second step (imode 1) the integration grids are
fixed, so the number of points is a fair weight. This is our own port of the idea to mint_module.f90 of the 3.5 series. The first
step and fixed-order runs keep the old weights. Run it before compiling. The script refuses a file whose text differs from the
one it was written for. A process with the patch has the file <process dir>/point_weights.json.
"""
import hashlib, json, sys

# mint_module.f90 is the same file in the releases 3.5.9 and 3.5.17
KNOWN = {"0d6536e7e2eef142193e07164a24d293b1a502627b0ec16865109cfc87dc532d": "3.5.9 and 3.5.17"}

EDITS = [
("""  double precision, dimension(nintegrals,3), private :: ans3,unc3
""", """  double precision, dimension(nintegrals,3), private :: ans3,unc3,npt3
  double precision, dimension(nintegrals), private :: npt_iter,npt_sum
"""),
("""    etot(1:nintegrals,0)=sum(etot(1:nintegrals,1:nchans),dim=2)
    do kchan=0,nchans
""", """    etot(1:nintegrals,0)=sum(etot(1:nintegrals,1:nchans),dim=2)
    npt_iter(1:nintegrals)=dble(ntotcalls(1:nintegrals))
    do kchan=0,nchans
"""),
("""    ans3(1:nintegrals,3)=vtot(1:nintegrals,0)
    unc3(1:nintegrals,3)=etot(1:nintegrals,0)
""", """    ans3(1:nintegrals,3)=vtot(1:nintegrals,0)
    unc3(1:nintegrals,3)=etot(1:nintegrals,0)
    npt3(1:nintegrals,1:2)=npt3(1:nintegrals,2:3)
    npt3(1:nintegrals,3)=npt_iter(1:nintegrals)
"""),
("""          chi2_l3(i)=chi2_l3(i)/2d0 ! three iterations, so 2 degrees of freedom
""", """          if (imode.eq.1 .and. .not.fixed_order .and. &
               sum(npt3(i,1:3),mask=i.eq.1.or.unc3(i,1:3).ne.0d0).gt.0d0) then
! fixed grids: weights from the number of points
             ans_l3(i)=sum(npt3(i,1:3)*ans3(i,1:3),mask=i.eq.1.or.unc3(i,1:3).ne.0d0) &
                  /sum(npt3(i,1:3),mask=i.eq.1.or.unc3(i,1:3).ne.0d0)
             unc_l3(i)=sqrt(sum((npt3(i,1:3)*unc3(i,1:3))**2)) &
                  /sum(npt3(i,1:3),mask=i.eq.1.or.unc3(i,1:3).ne.0d0)
             chi2_l3(i)=0d0
             do j=1,3
                if (unc3(i,j).ne.0d0) chi2_l3(i)=chi2_l3(i)+((ans3(i,j)-ans_l3(i))/unc3(i,j))**2
             enddo
          endif
          chi2_l3(i)=chi2_l3(i)/2d0 ! three iterations, so 2 degrees of freedom
"""),
("""    integer i,kchan
    HwU_values(1)=etot(1,0)
""", """    integer i,kchan
    double precision :: wold,wnew
    HwU_values(1)=etot(1,0)
"""),
("""       write (*,'(a,1x,e10.4)') 'Chi^2 per d.o.f.',0d0
    else
       do kchan=nchans,0,-1 ! go backwards so that kchan=0 goes last
""", """       write (*,'(a,1x,e10.4)') 'Chi^2 per d.o.f.',0d0
       npt_sum(1:nintegrals)=0d0
       where (etot(1:nintegrals,0).ne.0d0) npt_sum(1:nintegrals)=npt_iter(1:nintegrals)
       npt_sum(1)=npt_iter(1)
    elseif (imode.eq.1 .and. .not.fixed_order) then
! fixed grids: weights from the number of points
       do i=1,nintegrals
          if (i.ne.1 .and. etot(i,0).eq.0d0) cycle
          wnew=npt_iter(i)/(npt_sum(i)+npt_iter(i))
          wold=1d0-wnew
          do kchan=0,nchans
             ans(i,kchan)=wold*ans(i,kchan)+wnew*vtot(i,kchan)
             unc(i,kchan)=sqrt((wold*unc(i,kchan))**2+(wnew*etot(i,kchan))**2)
             if (etot(i,kchan).gt.0d0) chi2(i,kchan)=chi2(i,kchan) &
                  +(vtot(i,kchan)-ans(i,kchan))**2/etot(i,kchan)**2
          enddo
          npt_sum(i)=npt_sum(i)+npt_iter(i)
       enddo
       ans_chan(0:nchans)=ans(1,0:nchans)
       write (*,'(a,1x,e10.4)') 'Chi^2=',(vtot(1,0)-ans(1,0))**2/etot(1,0)**2
    else
       do kchan=nchans,0,-1 ! go backwards so that kchan=0 goes last
"""),
("""    unc3(1:nintegrals,1:3)=0d0
    HwU_values(1:2)=0d0
""", """    unc3(1:nintegrals,1:3)=0d0
    npt3(1:nintegrals,1:3)=0d0
    npt_iter(1:nintegrals)=0d0
    npt_sum(1:nintegrals)=0d0
    HwU_values(1:2)=0d0
"""),
]


def main(proc):
    p = proc + "/SubProcesses/mint_module.f90"
    t = open(p).read()
    sha = hashlib.sha256(t.encode()).hexdigest()
    if sha not in KNOWN:
        sys.exit("%s has the checksum %s, the patch was written for another text" % (p, sha))
    for old, new in EDITS:
        if t.count(old) != 1:
            sys.exit("place not found once: " + old.strip().split("\n")[0])
        t = t.replace(old, new)
    open(p, "w").write(t)
    json.dump({"source": KNOWN[sha], "sha256_before": sha, "sha256_after": hashlib.sha256(t.encode()).hexdigest()}, open(proc + "/point_weights.json", "w"), indent=1)
    print("point weights set in", p)


main(sys.argv[1])
