#!/usr/bin/env python3
# le vrai ecoute.py avec un faux modèle : se déclenche au temps T/appel
import os,sys,time
T=os.environ["T"]; sys.path.insert(0,os.environ["MOT_EVEIL_DOSSIER"])
import ecoute
class D:
    def __init__(s): s.t=float(open(T+"/t0").read())+float(open(T+"/appel").read()); s.fait=False
class V:
    def __init__(s,d): s.d=d; s.arme=time.time()<d.t
    def note(s,b): return 1.0 if s.arme and time.time()>=s.d.t else 0.0
ecoute.Detecteur=D; ecoute.Veille=V
ecoute.attendre()
