#!/usr/bin/env python3
"""Build-local source/consumer replay inputs from exact repo source files.
Only data-free source is copied. Caller supplies fresh work directory; actual
native graphs and model probe outputs remain in isolated local scratch.
"""
import argparse,json,pathlib,shutil
p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();repo=a.repo.resolve();out=a.out.resolve();out.mkdir();here=pathlib.Path(__file__).resolve().parent
source=repo/'src/ifc/m62_wall_source.rs';wrapper=repo/'src/ifc/m62_wall_opening_suppression.rs';shutil.copyfile(source,out/'wall_source.rs')
(out/'wall_suppression_replay.rs').write_text(wrapper.read_text()+'\n'+(here/'consumer_mutation_tail.rs').read_text());
for f in ['source_replay.rs','mutations.rs','wall_graph.rs']:
 shutil.copyfile(here/f,out/f)
text=(here/'consumer_replay.rs').read_text();text=text.replace('"@WALL_SOURCE@"',json.dumps(str(out/'wall_source.rs'))).replace('"@WRAPPER_REPLAY@"',json.dumps(str(out/'wall_suppression_replay.rs')));assert '@' not in text;(out/'consumer_replay.rs').write_text(text)
