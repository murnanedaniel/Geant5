"""Recorder of the trial points of MINT event generation (step 0 of docs/benchmarks/generation_sampling_design.md).

    record_patch.py <process dir>

Patches SubProcesses/mint_module.f90 in place. Event generation then writes every trial point of a channel job to
g5rec.bin in the job directory:
  header: 'G5R1', int32 ndim, int32 nint_used, int32 ifold(1:ndim)
  record: int8 part (vn: 1 virtual, 2 and 3 the others), int8 accepted, real*8 f(1), real*8 bound before the random
          threshold, int8 ncell(1:ndim)
No random number is drawn and no variable of MINT is changed, so the events stay the same. Refuses a file patched
already or one whose lines differ from those expected.
"""
import hashlib, json, os, sys

proc = sys.argv[1]
path = os.path.join(proc, "SubProcesses", "mint_module.f90")
s = open(path).read()
if "g5rec" in s:
    sys.exit(path + " is patched already")
before = hashlib.sha256(s.encode()).hexdigest()

def once(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("expected once in mint_module.f90: " + old.strip())
    s = s.replace(old, new)

decl = """
  integer, private :: g5r_unit=-1
  double precision, private :: g5r_bound
"""
once("\ncontains\n", decl + "\ncontains\n")
once("       call initialise_mint_gen\n",
     "       call initialise_mint_gen\n       call g5rec_open\n")
once("       call print_gen_counters\n",
     "       call print_gen_counters\n       if (g5r_unit.ge.0) close(g5r_unit)\n")
once("       call check_upper_bound(vn,found_point)\n",
     "       g5r_bound=upper_bound\n       call check_upper_bound(vn,found_point)\n"
     "       call g5rec_write(vn,found_point)\n")
subs = """
  subroutine g5rec_open
    implicit none
    open(newunit=g5r_unit,file='g5rec.bin',access='stream',form='unformatted',status='replace')
    write(g5r_unit) 'G5R1', int(ndim,4), int(nint_used,4), int(ifold(1:ndim),4)
  end subroutine g5rec_open

  subroutine g5rec_write(vn,found_point)
    implicit none
    integer :: vn
    logical :: found_point
    integer(1) :: acc
    acc=0
    if (found_point) acc=1
    write(g5r_unit) int(vn,1), acc, f(1), g5r_bound, int(ncell(1:ndim),1)
  end subroutine g5rec_write

end module mint_module
"""
once("\nend module mint_module\n", "\n" + subs)
open(path, "w").write(s)
json.dump({"file": "SubProcesses/mint_module.f90", "sha256_before": before,
           "sha256_after": hashlib.sha256(s.encode()).hexdigest()},
          open(os.path.join(proc, "g5rec_patch.json"), "w"), indent=1)
print("patched", path)
