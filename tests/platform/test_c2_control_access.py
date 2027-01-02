"""ACL correction regression: private temp fixtures only, no live repair."""
from copy import deepcopy
import ctypes.util
import json
import os
from pathlib import Path
import stat
import sys
from unittest.mock import patch

import pytest

pytest.importorskip('pwd')
from evaluation import c2_control_access as access


def test_minimal_named_user_access_has_no_group_other_or_write_shortcut():
    plan=access.policies(102,1000)
    parent=access.normalized_acl(plan[access.CONTROL])
    assert parent=={'user:':'rwx','user:102':'--x','user:1000':'--x',
                    'group:':'---','mask:':'--x','other:':'---'}
    socket=access.normalized_acl(plan[access.SOCKET])
    assert socket=={'user:':'rwx','user:1000':'--x','group:':'---','mask:':'--x','other:':'---'}
    receipt=access.normalized_acl(plan[access.RECEIPT])
    assert receipt=={'user:':'r--','user:102':'r--','user:1000':'r--',
                     'group:':'---','mask:':'r--','other:':'---'}
    assert set(plan)=={access.CONTROL,access.SOCKET,access.RECEIPT}
    assert access.EVIDENCE not in plan and access.PGDATA not in plan
    assert not (0o440 & 0o022)  # Existing unchanged receipt guard remains valid.


@pytest.mark.parametrize('ids',[(0,1000),(102,0),(102,102),(True,1000)])
def test_invalid_identity_mapping_is_rejected(ids):
    with pytest.raises(RuntimeError):access.policies(*ids)


@pytest.mark.parametrize('mask',[0o077,0o777,0])
def test_new_directory_mode_is_deterministic_and_never_overwrites(tmp_path,mask):
    path=tmp_path/'new';old=os.umask(mask)
    try:access.private_directory(path,os.getuid(),os.getgid())
    finally:os.umask(old)
    assert stat.S_IMODE(path.stat().st_mode)==0o700
    with pytest.raises(FileExistsError):access.private_directory(path,os.getuid(),os.getgid())


def test_old_mkdir_honors_restrictive_umask_reproducing_reported_failure(tmp_path):
    old=os.umask(0o077)
    try:(tmp_path/'old').mkdir(mode=0o755)
    finally:os.umask(old)
    assert stat.S_IMODE((tmp_path/'old').stat().st_mode)==0o700


def snapshot():
    return {'paths':{
        access.CONTROL:{'access_acl':access.normalized_acl('user::rwx\ngroup::---\nother::---\n')},
        access.SOCKET:{'access_acl':access.normalized_acl('user::rwx\ngroup::---\nother::---\n')},
        access.RECEIPT:{'access_acl':access.normalized_acl('user::r--\ngroup::r--\nother::r--\n')},
    }}


def test_exact_baseline_and_idempotent_policy_are_the_only_allowed_inputs():
    desired=access.policies(102,1000)
    access.validate_before(snapshot(),desired)
    complete=snapshot()
    for path,text in desired.items():complete['paths'][path]['access_acl']=access.normalized_acl(text)
    access.validate_before(complete,desired)
    # All diagnostic state remains JSON serializable, including partial failures.
    assert json.loads(json.dumps(complete))==complete


@pytest.mark.parametrize('entry,rights',[('other:','rwx'),('group:','r-x'),
    ('user:2000','--x'),('mask:','rwx')])
def test_unexpected_prior_permissions_stop_without_replacement(entry,rights):
    value=snapshot();value['paths'][access.CONTROL]['access_acl'][entry]=rights
    with pytest.raises(RuntimeError):access.validate_before(value,access.policies(102,1000))


def test_receipt_guard_accepts_named_read_mask_but_not_writable_metadata():
    from evaluation import c2_native_support as support
    value={'version':1,'namespace':'resolv_c2','system_identifier':'7726123599513313618',
           'pgdata':support.PGDATA,'socket':support.SOCKET}
    for mode,allowed in [(0o440,True),(0o460,False),(0o442,False)]:
        info=type('Info',(),{'st_uid':0,'st_mode':stat.S_IFREG|mode})()
        with patch.object(Path,'is_symlink',return_value=False), \
             patch.object(Path,'stat',return_value=info), \
             patch.object(Path,'read_text',return_value=json.dumps(value)), \
             patch.object(support,'require_namespace') as guard:
            if allowed:
                assert support.receipt()==value;guard.assert_called_once_with(value)
            else:
                with pytest.raises(RuntimeError):support.receipt()
                guard.assert_not_called()


@pytest.mark.skipif(sys.platform!='linux' or not ctypes.util.find_library('acl'),
                    reason='Linux libacl temporary-fixture regression')
def test_actual_libacl_readonly_fd_roundtrip_preserves_receipt_bytes_and_inode(tmp_path):
    path=tmp_path/'receipt';data=b'{"synthetic":"fixture only"}\n';path.write_bytes(data)
    before=path.stat();fd=os.open(path,os.O_RDONLY)
    try:
        acl=access.ACL();text=access.policies(102,1000)[access.RECEIPT]
        acl.set(fd,text)
        assert access.normalized_acl(acl.read(fd))==access.normalized_acl(text)
    finally:os.close(fd)
    assert path.read_bytes()==data and path.stat().st_ino==before.st_ino
    assert path.stat().st_mtime_ns==before.st_mtime_ns
    assert stat.S_IMODE(path.stat().st_mode)==0o440


def observed():
    result={}
    for user in ('postgres','venkat'):
        own=user=='postgres'
        result[user]={'receipt_sha256':'x','access':{
            access.CONTROL:[False,False,True],access.SOCKET:[own,own,True],
            access.RECEIPT:[True,False,False],access.EVIDENCE:[own]*3,access.PGDATA:[own]*3}}
    return result


def test_both_identity_probes_must_prove_read_only_receipt_and_private_evidence():
    access.validate_probes(observed(),'x')
    for user in ('postgres','venkat'):
        bad=deepcopy(observed());bad[user]['access'][access.RECEIPT][0]=False
        with pytest.raises(RuntimeError):access.validate_probes(bad,'x')
    for path in (access.CONTROL,access.SOCKET,access.RECEIPT,access.EVIDENCE,access.PGDATA):
        bad=deepcopy(observed());bad['venkat']['access'][path][1]=True
        with pytest.raises(RuntimeError):access.validate_probes(bad,'x')
