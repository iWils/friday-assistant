t=open("gabarit.sh").read()
open("essai-kroko.sh","w").write(t.replace("@@CLIPS@@\n",open("clips.txt").read()).replace("@@PROG@@\n",open("prog.py").read()))
