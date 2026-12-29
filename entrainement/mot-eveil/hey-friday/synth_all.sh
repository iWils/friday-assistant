cd /tmp/w/tr
run(){ /tmp/w/v/bin/python synth_hf.py $1 $2 $3 $4 >> hf/synth.log 2>&1; }
( run pos fr 1 700; run neg fr 11 700; run pos fr 5 500 ) &
( run pos fr 2 700; run neg fr 12 700; run neg en 14 500 ) &
( run pos en 3 600; run pos fr 4 700; run neg fr 13 600 ) &
( run pos fr 101 250; run neg fr 102 300; run pos fr 6 500; run neg fr 15 400) &
wait; echo TOUT >> hf/synth.log
