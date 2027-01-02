"""Export only reviewed committed operator source; no install/sudo/download."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

FILES = ('evaluation/c2_operator.py','evaluation/c2_native_support.py','evaluation/c2_control_access.py',
         'db/__init__.py','db/knowledge_worker_security.py','db/knowledge_worker_attestation.py')


def export(revision, output):
    commit=subprocess.check_output(['git','rev-parse','--verify',revision+'^{commit}'],text=True).strip()
    path=Path(output); path.mkdir(mode=0o700,exist_ok=False)
    files={}
    for name in FILES:
        data=subprocess.check_output(['git','show',commit+':'+name])
        target=path/name; target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data); files[name]=hashlib.sha256(data).hexdigest()
    # The application uses a namespace package. Make only the isolated operator
    # export a closed package so unrelated site-packages cannot supply modules.
    (path/'evaluation/__init__.py').write_bytes(b'')
    files['evaluation/__init__.py']=hashlib.sha256(b'').hexdigest()
    (path/'capsule.json').write_text(json.dumps({'revision':commit,'files':files,
        'generated_files':['evaluation/__init__.py']},sort_keys=True,indent=2)+'\n')
    return commit


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();print(export(args.revision,args.output))
