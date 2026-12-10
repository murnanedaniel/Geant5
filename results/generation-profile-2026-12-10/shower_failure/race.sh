cd $1; L=$(ls -d /spack/opt/spack/linux-x86_64/lhapdf-*); S=NNPDF23_nlo_as_0119_qed; D=$L/share/LHAPDF
mkdir ref; tar xzf tar/$S.tar.gz -C ref; R=$(cd ref/$S && cat * | sha256sum)
python3 srv.py tar 4 & srv=$!; sleep 1
i() { $L/bin/lhapdf --source http://127.0.0.1:18473/ install $S > $1.log 2>&1; }
for off in 1 2 3 3.8 4.2 4.6 5; do
 rm -rf $D/$S $D/$S.tar.gz; i a & a=$!; sleep $off; [ -d $D/$S ] && e=" (set directory there already)" || e=""; i b & b=$!; wait $a $b
 n=$(ls $D/$S 2>/dev/null | wc -l); [ "$(cd $D/$S 2>/dev/null && cat * 2>/dev/null | sha256sum)" = "$R" ] && r=complete || r=DAMAGED
 echo "offset $off s: $n of $(ls ref/$S | wc -l) files, $r$e | a: $(tr '\r' '\n' < a.log | grep -h 'Unable\|Error\|already' | head -1 | cut -c1-60) | b: $(tr '\r' '\n' < b.log | grep -h 'Unable\|Error\|already' | head -1 | cut -c1-60)"
 rm -rf d; mkdir d; cp x/Pythia8.exe x/Pythia8.cmd x/shower.sh d; ln -s $(ls -d /spack/opt/spack/linux-x86_64/pythia8-*/share/Pythia8/xmldoc) d/xmldoc; cp small.lhe d/events.lhe
 ( cd d; s=$(date +%s.%N); bash ./shower.sh HEP2 "" >out 2>&1; echo "    shower $(python3 -c "import time;print('%.2f s'%(time.time()-$s))"), output $([ -e Pythia8.hep ] && stat -c %s Pythia8.hep || echo none) $(grep -i "PYTHIA Error\|PYTHIA Abort\|terminate\|what()" mcatnlo_run.log | head -1 | cut -c1-120)" )
done; kill $srv
