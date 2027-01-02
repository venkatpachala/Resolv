"""Scoped POSIX ACL correction. Never starts PostgreSQL or rewrites a receipt.

Live repair is owner-review gated. Invoke only from a new root-owned immutable
capsule; do not sudo this worktree file. libacl avoids installing ACL utilities.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
CONTROL='/run/resolv-c2'
SOCKET=CONTROL+'/socket'
RECEIPT=CONTROL+'/receipt.json'
EVIDENCE=CONTROL+'/evidence'
PGDATA='/var/lib/postgresql/resolv_c2_qualification'


def require(condition,message='C2 filesystem access guard failed'):
    if not condition:raise RuntimeError(message)


def policies(postgres_uid,venkat_uid):
    require(type(postgres_uid) is int and type(venkat_uid) is int and
            postgres_uid>0 and venkat_uid>0 and postgres_uid!=venkat_uid)
    return {
        CONTROL:f'user::rwx\nuser:{postgres_uid}:--x\nuser:{venkat_uid}:--x\ngroup::---\nmask::--x\nother::---\n',
        SOCKET:f'user::rwx\nuser:{venkat_uid}:--x\ngroup::---\nmask::--x\nother::---\n',
        RECEIPT:f'user::r--\nuser:{postgres_uid}:r--\nuser:{venkat_uid}:r--\ngroup::---\nmask::r--\nother::---\n',
    }


def normalized_acl(text):
    result={}
    for line in text.splitlines():
        line=line.split('#',1)[0].strip()
        if not line:continue
        parts=line.split(':');require(len(parts)==3)
        tag,who,rights=parts
        require(tag in ('user','group','mask','other') and
                re.fullmatch('[r-][w-][x-]',rights) is not None)
        if who:
            require(tag=='user','Unexpected named group ACL')
            who=str(int(who)) if who.isdecimal() else str(pwd.getpwnam(who).pw_uid)
        key=tag+':'+who;require(key not in result,'Duplicate ACL entry')
        result[key]=rights
    return result


class ACL:
    def __init__(self):
        self.lib=ctypes.CDLL('libacl.so.1',use_errno=True)
        signatures={
            'acl_get_fd':([ctypes.c_int],ctypes.c_void_p),
            'acl_get_file':([ctypes.c_char_p,ctypes.c_int],ctypes.c_void_p),
            'acl_from_text':([ctypes.c_char_p],ctypes.c_void_p),
            'acl_to_text':([ctypes.c_void_p,ctypes.POINTER(ctypes.c_ssize_t)],ctypes.c_void_p),
            'acl_valid':([ctypes.c_void_p],ctypes.c_int),
            'acl_set_fd':([ctypes.c_int,ctypes.c_void_p],ctypes.c_int),
            'acl_free':([ctypes.c_void_p],ctypes.c_int),
        }
        for name,(args,result) in signatures.items():
            fn=getattr(self.lib,name);fn.argtypes=args;fn.restype=result
    def text(self,pointer):
        require(bool(pointer),'ACL read failed')
        data=None
        try:
            size=ctypes.c_ssize_t();data=self.lib.acl_to_text(pointer,ctypes.byref(size))
            require(bool(data),'ACL text conversion failed')
            return ctypes.string_at(data,size.value).decode('ascii')
        finally:
            if data:self.lib.acl_free(data)
            self.lib.acl_free(pointer)
    def read(self,fd):return self.text(self.lib.acl_get_fd(fd))
    def default(self,path):return self.text(self.lib.acl_get_file(os.fsencode(path),0x4000))
    def set(self,fd,text):
        pointer=self.lib.acl_from_text(text.encode('ascii'))
        require(bool(pointer),'ACL policy parse failed')
        try:
            require(self.lib.acl_valid(pointer)==0,'ACL policy is invalid')
            if self.lib.acl_set_fd(fd,pointer)!=0:
                raise OSError(ctypes.get_errno(),'Scoped ACL set failed')
        finally:self.lib.acl_free(pointer)


def private_directory(path,uid,gid):
    """Only for absent/new paths; deterministic owner mode despite umask."""
    Path(path).mkdir(mode=0o700,exist_ok=False)
    os.chown(path,uid,gid)
    os.chmod(path,0o700)  # One new inode, never recursive or an existing path.


def capture(pin,receipt_sha256,source_commit):
    require(os.getuid()==0,'Filesystem operator must be root')
    require(type(pin) is str and re.fullmatch('[1-9][0-9]{0,19}',pin) and
            pin!='7725449361572733740')
    require(re.fullmatch('[0-9a-f]{64}',receipt_sha256) is not None)
    require(re.fullmatch('[0-9a-f]{40}',source_commit) is not None)
    acl=ACL();pg=pwd.getpwnam('postgres');venkat=pwd.getpwnam('venkat');items={}
    for path,uid,directory in [(CONTROL,0,True),(SOCKET,pg.pw_uid,True),
        (RECEIPT,0,False),(EVIDENCE,pg.pw_uid,True),(PGDATA,pg.pw_uid,True)]:
        info=os.lstat(path)
        require(not stat.S_ISLNK(info.st_mode) and info.st_uid==uid)
        require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|(os.O_DIRECTORY if directory else 0))
        try:
            current=os.fstat(fd);require((current.st_dev,current.st_ino)==(info.st_dev,info.st_ino))
            item=dict(device=info.st_dev,inode=info.st_ino,uid=uid,gid=info.st_gid,
                      mode=stat.S_IMODE(info.st_mode),access_acl=normalized_acl(acl.read(fd)))
            if directory:require(not normalized_acl(acl.default(path)),'Unexpected default ACL')
            if path==RECEIPT:
                require(info.st_nlink==1 and info.st_size<=65536)
                data=os.read(fd,65537);require(len(data)<=65536)
                require(hashlib.sha256(data).hexdigest()==receipt_sha256,'Receipt changed')
                value=json.loads(data)
                item.update(sha256=receipt_sha256,mtime_ns=info.st_mtime_ns)
        finally:os.close(fd)
        items[path]=item
    require(value['system_identifier']==pin and value['source_commit']==source_commit)
    require(value['pgdata']==PGDATA and value['socket']==SOCKET and value['namespace']=='resolv_c2')
    require((items[PGDATA]['device'],items[PGDATA]['inode'])==(value['data_device'],value['data_inode']))
    ns=os.stat('/run/netns/resolv_c2')
    require(ns.st_uid==0 and (ns.st_dev,ns.st_ino)==(value['namespace_device'],value['namespace_inode']))
    for path in (EVIDENCE,PGDATA):
        require(items[path]['mode']==0o700 and items[path]['access_acl']==normalized_acl('user::rwx\ngroup::---\nother::---\n'))
    return {'pin':pin,'receipt_sha256':receipt_sha256,'source_commit':source_commit,'paths':items}


def validate_before(snapshot,desired):
    base=normalized_acl('user::rwx\ngroup::---\nother::---\n')
    file_bases=[normalized_acl(t) for t in ('user::r--\ngroup::r--\nother::r--\n',
                  'user::r--\ngroup::---\nother::---\n','user::rw-\ngroup::---\nother::---\n')]
    for path,text in desired.items():
        allowed=file_bases if path==RECEIPT else [base]
        require(snapshot['paths'][path]['access_acl'] in [*allowed,normalized_acl(text)],
                'Unexpected existing access ACL; no automatic replacement')


def probes():
    code="""import os,json
paths=('/run/resolv-c2','/run/resolv-c2/socket','/run/resolv-c2/receipt.json','/run/resolv-c2/evidence','/var/lib/postgresql/resolv_c2_qualification')
v={'uid':os.getuid(),'access':{p:[os.access(p,m) for m in (os.R_OK,os.W_OK,os.X_OK)] for p in paths}}
try:
 import hashlib
 with open('/run/resolv-c2/receipt.json','rb') as f:v['receipt_sha256']=hashlib.sha256(f.read()).hexdigest()
except OSError as e:v['receipt_errno']=e.errno
print(json.dumps(v))
"""
    result={}
    for name in ('postgres','venkat'):
        proc=subprocess.run(['/usr/sbin/runuser','-u',name,'--','/usr/bin/env','-i',
             'PATH=/usr/bin:/bin',sys.executable,'-I','-B','-c',code],
             check=True,capture_output=True,text=True)
        value=json.loads(proc.stdout);require(value['uid']==pwd.getpwnam(name).pw_uid)
        result[name]=value
    return result


def validate_probes(observed,receipt_sha256):
    for user in ('postgres','venkat'):
        p=observed[user];access=p['access']
        require(p.get('receipt_sha256')==receipt_sha256,'Identity cannot read exact receipt')
        require(access[CONTROL]==[False,False,True])
        require(access[SOCKET]==([True,True,True] if user=='postgres' else [False,False,True]))
        require(access[RECEIPT]==[True,False,False])
        for path in (EVIDENCE,PGDATA):
            require(access[path]==([True,True,True] if user=='postgres' else [False,False,False]))


def repair(pin,receipt_sha256,source_commit):
    before=capture(pin,receipt_sha256,source_commit)
    desired=policies(pwd.getpwnam('postgres').pw_uid,pwd.getpwnam('venkat').pw_uid)
    validate_before(before,desired);acl=ACL();applied=[]
    # All paths/ACLs are checked before mutation. Changes are per-inode, not an
    # atomic transaction: any partial failure stops and retains evidence, never
    # rolls back over an administrator's concurrent change.
    try:
        for path,text in desired.items():
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|(os.O_DIRECTORY if path!=RECEIPT else 0))
            try:
                st=os.fstat(fd);expected=before['paths'][path]
                require((st.st_dev,st.st_ino)==(expected['device'],expected['inode']))
                require(normalized_acl(acl.read(fd))==expected['access_acl'])
                acl.set(fd,text);applied.append(path)
                require(normalized_acl(acl.read(fd))==normalized_acl(text))
            finally:os.close(fd)
        after=capture(pin,receipt_sha256,source_commit)
        for path in desired:
            for field in ('device','inode','uid','gid'):
                require(before['paths'][path][field]==after['paths'][path][field])
        require(before['paths'][RECEIPT]['mtime_ns']==after['paths'][RECEIPT]['mtime_ns'])
        observed=probes();validate_probes(observed,receipt_sha256)
        return {'status':'repaired','before':before,'after':after,'identities':observed}
    except Exception:
        print(json.dumps({'status':'failed','applied_paths':applied,'before':before}))
        raise


def configure_new(pin,source_commit):
    data=Path(RECEIPT).read_bytes()
    return repair(pin,hashlib.sha256(data).hexdigest(),source_commit)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['inspect','repair','verify'])
    parser.add_argument('--pin',required=True);parser.add_argument('--receipt-sha256',required=True)
    parser.add_argument('--source-commit',required=True);parser.add_argument('--ack')
    args=parser.parse_args()
    from evaluation.c2_operator import capsule_guard
    capsule_guard();require(os.getuid()==0)
    if args.phase=='repair':
        require(args.ack=='C2-TRAVERSAL-ONLY')
        report=repair(args.pin,args.receipt_sha256,args.source_commit)
    else:
        state=capture(args.pin,args.receipt_sha256,args.source_commit);observed=probes()
        if args.phase=='verify':
            desired=policies(pwd.getpwnam('postgres').pw_uid,pwd.getpwnam('venkat').pw_uid)
            for path,text in desired.items():require(state['paths'][path]['access_acl']==normalized_acl(text))
            validate_probes(observed,args.receipt_sha256)
        report={'status':args.phase,'state':state,'identities':observed}
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception:
        raise SystemExit('C2 access phase stopped. Preserve partial state; no automatic retry.') from None
