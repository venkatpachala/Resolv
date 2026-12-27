"""Read-only credential metadata audit; never returns a key, hash or reveal payload."""
import argparse,json,os
from pathlib import Path
from datetime import datetime,timedelta
from evaluation.supabase_stage import PROJECT,environment,connect


def main():
 p=argparse.ArgumentParser();p.add_argument('--project-ref',required=True);a=p.parse_args()
 if a.project_ref!=PROJECT:p.error('Pinned project only')
 os.environ.update(environment('resolv_app'))
 from controlplane.vault import open_seal
 from controlplane.keys import _hash
 c=connect('resolv_app');c.set_session(readonly=True)
 report={'project_ref':PROJECT,'read_only':True,'writes':0,'scanned':0,'plaintext_reveal':0,'encrypted_reveal':0,'absent_reveal':0,'hash_matches_recoverable_material':0,'unrecoverable_encrypted':0,'synthetic_scope':True,'active_plaintext':0,'revoked_plaintext':0,'old_reveal_window_exceeded':0,'new_v2_encrypted':0,'affected_records':[]}
 with c.cursor()as q:
  q.execute('SELECT id FROM tenants');tenants=[r[0]for r in q.fetchall()]
  assert all(t.startswith(('p2b_','p3a'))for t in tenants),'Unexpected tenant scope'
  q.execute('SELECT tenant_id,key_hash,reveal_once,revoked_at,created_at,id,role,mode FROM api_keys')
  for tenant,digest,reveal,revoked,created,identity,role,mode in q.fetchall():
   report['scanned']+=1
   if not reveal:report['absent_reveal']+=1;continue
   if reveal.startswith('enc:'):
    report['encrypted_reveal']+=1
    if reveal.startswith('enc:v2:'):report['new_v2_encrypted']+=1
    try:raw=open_seal(reveal)
    except ValueError:report['unrecoverable_encrypted']+=1;continue
   else:
    report['plaintext_reveal']+=1;raw=reveal
    report['revoked_plaintext'if revoked else'active_plaintext']+=1
    report['affected_records'].append({'id':identity,'tenant_id':tenant,'role':role,'mode':mode,'active':revoked is None})
   if _hash(raw)==digest:report['hash_matches_recoverable_material']+=1
   if created<datetime.utcnow()-timedelta(minutes=10):report['old_reveal_window_exceeded']+=1
 c.rollback();c.close()
 Path('docs/backend-release/evidence/phase3a/key-audit-detailed.json').write_text(json.dumps(report,indent=2)+'\n')
 print('Read-only key metadata audit complete; no credential material emitted')


if __name__=='__main__':main()
