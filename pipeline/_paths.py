import pathlib,sys
P=pathlib.Path(__file__).resolve().parent;R=P.parent
for x in(R,P):
    if str(x) not in sys.path:sys.path.insert(0,str(x))