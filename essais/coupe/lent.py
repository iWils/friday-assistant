#!/tmp/w/sim/v/bin/python
"""lent.py FACTEUR cmd... : fait tourner cmd FACTEUR fois plus lentement (SIGSTOP/SIGCONT)."""
import os,sys,time,signal
F=float(sys.argv[1]); p=os.fork()
if not p: os.execvp(sys.argv[2],sys.argv[2:])
def tr(s,_):
    os.kill(p,signal.SIGCONT); os.kill(p,s)
signal.signal(signal.SIGTERM,tr); signal.signal(signal.SIGINT,tr)
RUN=.004
while True:
    try:
        os.kill(p,signal.SIGCONT); t=time.perf_counter(); time.sleep(RUN); 
        if F>1: os.kill(p,signal.SIGSTOP); time.sleep((time.perf_counter()-t)*(F-1)); 
    except ProcessLookupError: break
    q,s=os.waitpid(p,os.WNOHANG)
    if q: sys.exit(os.waitstatus_to_exitcode(s) if os.waitstatus_to_exitcode(s)>=0 else 1)
