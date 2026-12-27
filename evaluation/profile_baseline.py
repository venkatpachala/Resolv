"""Load only changed runtime modules from the preserved checkpoint for comparison.

This is benchmark-only, runs before application import and never writes the
working tree. It permits the accepted Phase3A commit only, not arbitrary code.
"""
import importlib.abc,importlib.util,subprocess,sys,hashlib
from pathlib import Path
CHECKPOINT='7cd961ce56696e2d2748ce931a29e4c88aa897e0'
MODULES=('identity.security_sessions','controlplane.http','gateway.main','gateway.routers.desk',
         'memory.service','interactions.service','config.loaders','config.tenant_contract',
         'rag.managed','controlplane.inbox')


class CheckpointModules(importlib.abc.MetaPathFinder,importlib.abc.Loader):
    def __init__(self,root,checkpoint=CHECKPOINT,modules=MODULES):
        self.root=root;self.sources={};self.hashes={}
        for module in modules:
            assert module not in sys.modules,'Baseline must be selected before runtime import'
            path=module.replace('.','/')+'.py'
            data=subprocess.check_output(['git','show',checkpoint+':'+path],cwd=root)
            self.sources[module]=(path,data);self.hashes[path]=hashlib.sha256(data).hexdigest()
    def find_spec(self,fullname,path=None,target=None):
        return importlib.util.spec_from_loader(fullname,self)if fullname in self.sources else None
    def create_module(self,spec):return None
    def exec_module(self,module):
        path,data=self.sources[module.__name__];module.__file__=str(self.root/path)
        exec(compile(data,module.__file__,'exec'),module.__dict__)


def install():
    loader=CheckpointModules(Path.cwd());sys.meta_path.insert(0,loader);return loader


def install_phase4a():
    checkpoint='e001b387f4ef256be60418802d130b15a10e0365'
    # Pinned accepted Phase4A runtime, including all modules Phase4B changes.
    modules=MODULES+('db.session','runtime.chat_command','runtime.chat_service',
        'runtime.support_runtime','runtime.context','workflows.lease','workflows.tools','controlplane.turns','orchestration.graph',
        'orchestration.escalation_policy','orchestration.supervisor','orchestration.planner',
        'common.llm','agents.qa','rag.reranker','tools.base.tool','tools.base.http','workflows.engine')
    loader=CheckpointModules(Path.cwd(),checkpoint,tuple(dict.fromkeys(modules)))
    sys.meta_path.insert(0,loader)
    return loader
