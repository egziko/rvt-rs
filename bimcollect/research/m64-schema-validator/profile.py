import cProfile, json, pathlib, pstats, sys, time
import ifcopenshell
import ifcopenshell.validate as validation
p=pathlib.Path(sys.argv[1])
class L(validation.json_logger):
    def __init__(self):
        super().__init__(); self.counts={}
    def log(self,l,m,*a): self.counts[l]=self.counts.get(l,0)+1
t=time.monotonic(); f=ifcopenshell.open(str(p)); print('open',time.monotonic()-t,flush=True)
l=L(); prof=cProfile.Profile(); t=time.monotonic(); prof.runcall(validation.validate,f,l,False)
print('validation',time.monotonic()-t,l.counts,flush=True)
prof.dump_stats(sys.argv[2]); pstats.Stats(prof).strip_dirs().sort_stats('cumulative').print_stats(55)
