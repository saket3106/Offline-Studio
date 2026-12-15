"""Local model references in the existing database; never copy/delete weights.

Metadata is untrusted and cannot grant native capabilities. Inspection is bounded
and import/selection happen in the existing asynchronous workspace worker.
"""
import json,time,uuid,os,re,stat,contextlib
from pathlib import Path
from urllib.parse import urlsplit
from model_inspection import inspect_gguf,ordinary_file,identity
from model_runtime import ModelInfo,Family,estimate_memory,gguf_quantization_label,model_display_name

SCHEMA='CREATE TABLE local_model_references(id TEXT PRIMARY KEY,path TEXT COLLATE NOCASE UNIQUE NOT NULL,observation TEXT NOT NULL,details TEXT NOT NULL,created REAL NOT NULL)'


class ModelLibrary:
    def __init__(self,workspace):self.ws=workspace

    @contextlib.contextmanager
    def _mutation(self):
        with self.ws.lock:
            if self.ws.con.in_transaction:raise RuntimeError('Finish the database transaction before changing model references.')
            with self.ws.con:yield

    def _exists(self):
        row=self.ws.con.execute("SELECT type,sql FROM sqlite_master WHERE name='local_model_references'").fetchone()
        if not row:return False
        if row[0]!='table' or ' '.join(str(row[1]).split()).casefold()!=' '.join(SCHEMA.split()).casefold():
            raise RuntimeError('Model reference schema requires recovery review; no migration or write was attempted.')
        if self.ws.con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name='local_model_references'").fetchone():
            raise RuntimeError('Unreviewed model reference trigger; registry access stopped without changes.')
        return True

    def _initialize(self):
        with self.ws.lock:
            if self._exists():return
            if self.ws.con.in_transaction:raise RuntimeError('Finish the database transaction before importing models.')
            from workspace_services import online_backup
            online_backup(self.ws.con,self.ws.directory/'backups','pre-model-library')
            with self.ws.con:self.ws.con.execute(SCHEMA)

    def list(self):
        with self.ws.lock:
            if not self._exists():return []
            rows=self.ws.con.execute('SELECT id,path,observation,details,created FROM local_model_references ORDER BY created DESC').fetchall()
        result=[]
        for mid,path,observation,details,created in rows:
            row=json.loads(details);row.update(id=mid,path=path,created=created)
            declared=row.get('declared',{})
            row['name']=model_display_name(declared.get('name') or row.get('name','Local model'),
                declared.get('quantizationFileType',row.get('quantizationFileType')))
            try:_,st=ordinary_file(Path(path));row['fileState']='present' if list(identity(st))==json.loads(observation) else 'changed'
            except (OSError,ValueError):row['fileState']='missing-or-unsafe'
            result.append(row)
        return result

    def import_file(self,path,cancel=None):
        selected=Path(path)
        if selected.suffix.lower()!='.gguf':raise ValueError('Import an existing local GGUF file.')
        inspection=inspect_gguf(selected,cancel_event=cancel);model=ModelInfo.from_inspection(inspection)
        details=model.capability_report()
        quant=model.metadata.get('general.file_type')
        details['quantizationLabel']=gguf_quantization_label(quant)
        split=model.metadata.get('split.count',1)
        text_candidate=chat_architecture(model) and type(split) is int and split==1 and bool(model.template_sha256)
        details.update(selectable=text_candidate,selectionWarning=('Native compatibility is unverified. Selection is experimental and requires confirmation.' if text_candidate else 'This reference cannot be selected for chat: unknown/specialist architecture, missing template or incomplete split model.'),
                       templateSha256=model.template_sha256,headerMetadataSha256=model.header_sha256,
                       quantizationFileType=model.metadata.get('general.file_type'))
        if cancel and cancel.is_set():raise RuntimeError('Model import cancelled before database write.')
        self._initialize()
        with self._mutation():
            if cancel and cancel.is_set():raise RuntimeError('Model import cancelled before commit.')
            path=str(selected);existing=self.ws.con.execute('SELECT id FROM local_model_references WHERE path=?',(path,)).fetchone()
            mid=existing[0] if existing else uuid.uuid4().hex
            self.ws.con.execute('INSERT INTO local_model_references VALUES(?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET observation=excluded.observation,details=excluded.details',
                                (mid,path,json.dumps(model.observation),json.dumps(details),time.time()))
        return {'id':mid,'details':details,'weightsCopied':False,'committed':True}

    def selected(self,mid,cancel=None):
        with self.ws.lock:
            if not self._exists():raise ValueError('No imported models.')
            row=self.ws.con.execute('SELECT path,observation,details FROM local_model_references WHERE id=?',(mid,)).fetchone()
        if not row:raise ValueError('Model reference no longer exists.')
        path,observation,details=row;details=json.loads(details)
        if not details.get('selectable'):raise ValueError(details['selectionWarning'])
        current=inspect_gguf(Path(path),cancel_event=cancel)
        if list(current['fileObservation'])!=json.loads(observation) or current['headerMetadataSha256']!=details['headerMetadataSha256']:
            raise ValueError('The model changed. Import and review it again; nothing was loaded.')
        return path,ModelInfo.from_inspection(current)

    def remove_reference(self,mid,active_path='',cancel=None,*,loaded_path=''):
        with self._mutation():
            if cancel and cancel.is_set():raise RuntimeError('Reference removal cancelled before commit.')
            if not self._exists():raise ValueError('No imported models.')
            row=self.ws.con.execute('SELECT path,details FROM local_model_references WHERE id=?',(mid,)).fetchone()
            if not row:raise ValueError('Model reference no longer exists.')
            if active_path and _same_path(active_path,row[0]):raise ValueError('Select another model before removing the active/default reference.')
            if loaded_path and _same_path(loaded_path,row[0]):raise ValueError('Unload the running model before removing its reference.')
            columns={r[1] for r in self.ws.con.execute('PRAGMA table_info(chats)')}
            if 'model_override' in columns:
                details=json.loads(row[1]);references={mid,row[0],Path(row[0]).name,details.get('name','')}-{''}
                marks=','.join('?' for _ in references)
                if self.ws.con.execute('SELECT 1 FROM chats WHERE model_override COLLATE NOCASE IN ('+marks+') LIMIT 1',tuple(references)).fetchone():
                    raise ValueError('A conversation uses this model reference. Change its model selection before removing the reference; chats and weights are preserved.')
            self.ws.con.execute('DELETE FROM local_model_references WHERE id=?',(mid,))
        return {'removedReference':True,'weightFilesDeleted':False,'committed':True}

    def action(self,args,engine,cancel,progress,*,save_settings=None):
        if cancel and cancel.is_set():raise RuntimeError('Model operation cancelled before dispatch.')
        op=args.get('operation')
        if op=='discover':return discover_models(args.get('directory',''),cancel)
        if op=='list':return {'models':self.list(),'status':engine.chat_status()}
        if op=='import':return self.import_file(args.get('path',''),cancel)
        if op=='remove':
            loaded_path=getattr(getattr(engine,'runtime',None),'model_path','')
            return self.remove_reference(args.get('id',''),engine.cfg.get('gpt_oss_gguf',''),cancel,loaded_path=loaded_path if isinstance(loaded_path,(str,os.PathLike)) else '')
        if op=='select':
            if args.get('reviewed') is not True:raise ValueError('Review and confirm experimental model selection first.')
            path,model=self.selected(args.get('id',''),cancel)
            if args.get('reviewedHeader')!=model.header_sha256:raise ValueError('Model review identity changed; review again.')
            if not callable(save_settings):raise RuntimeError('Settings persistence unavailable.')
            if cancel and cancel.is_set():raise RuntimeError('Selection cancelled before settings commit.')
            # Existing owner serializes this action with model operations.
            save_settings({'chat_backend':'bundled','gpt_oss_gguf':path,'chat_model':model.display_name})
            return {'selected':True,'modelName':model.display_name,'nativeVerified':False,'committed':True}
        if op=='load':
            name=engine.text_runtime.load(progress=progress,cancel_event=cancel)
            return {'loaded':True,'modelName':name,'nativeCompatibilityAccepted':False,'committed':True}
        if op=='unload':engine.text_runtime.unload();return {'unloaded':True,'committed':True}
        if op=='estimate':
            path,model=self.selected(args.get('id',''),cancel)
            from integrated_runtime import physical_memory_status,available_cuda_memory
            memory=physical_memory_status() or {}
            try:context=int(args.get('context') or 2048)
            except (TypeError,ValueError):context=2048
            return estimate_memory(model,context if context>0 else 2048,available_ram=memory.get('available'),total_ram=memory.get('total'),available_vram=available_cuda_memory() or 0,profile=args.get('profile','balanced'))
        if op=='hardware':return {**recommendations(detect_hardware(refresh=bool(args.get('refresh')))),'files':installed_models(engine.cfg)}
        if op=='useVoice':
            entry=catalog_entry(args.get('id',''))
            if entry['kind']!='voice' or not installed_path(entry):raise ValueError('Download this voice model first.')
            if not callable(save_settings):raise RuntimeError('Settings persistence unavailable.')
            save_settings({'voice_model_path':entry['file']})
            return {'voiceModel':entry['file'],'committed':True}
        if op=='useAssistant':
            # U6 (2026-12-01): Live Voice and the Assistant use a model that hears speech (setting assistant_model).
            if not callable(save_settings):raise RuntimeError('Settings persistence unavailable.')
            if not args.get('id'):  # back to one model for everything
                save_settings({'assistant_model':''});return {'assistantModel':'','committed':True}
            entry=catalog_entry(args.get('id',''))
            path=installed_path(entry)
            if entry['kind']!='chat' or 'hearing' not in (entry.get('caps') or ()):raise ValueError('This model cannot hear speech.')
            if not path or not all(extra_installed(x) for x in extra_entries(entry)):raise ValueError('Download this model first.')
            save_settings({'assistant_model':str(path)})
            return {'assistantModel':str(path),'committed':True}
        if op=='useImages':
            entry=image_entry(args.get('path') or '') if args.get('path') else catalog_entry(args.get('id',''))
            path=(args.get('path') or installed_path(entry)) if entry and entry['kind']=='image' else ''
            if not path or not Path(path).is_file() or not all(extra_installed(x) for x in extra_entries(entry)):raise ValueError('Download this image model first.')
            if not callable(save_settings):raise RuntimeError('Settings persistence unavailable.')
            save_settings({**image_settings(entry),'flux_model':Path(path).name});return {'imageModel':entry['name'],'committed':True}
        if op in ('hubSearch','hubFiles'):
            import hub_library
            return getattr(hub_library,'search' if op=='hubSearch' else 'files')(args,hardware_tier(detect_hardware()))
        raise ValueError('Unsupported model library operation.')


# Chat models of these families run on the engine's own chat template. Whether a build really knows one is read from its files.
CHAT_ARCHITECTURES=frozenset('''qwen2 qwen2moe qwen3next qwen4exp llama4 mistral3 phi3 granite granitemoe granitehybrid lfm2 lfm2moe nemotron_h
    nemotron_h_moe smollm3 seed_oss glm4 glm4moe deepseek2 exaone4 ernie4_5 ernie4_5-moe falcon-h1 hunyuan-dense minicpm5 nanbeige'''.split())
KNOWN_FAMILIES=frozenset('gpt-oss qwen3 qwen3moe qwen35 qwen35moe llama gemma gemma2 gemma3 gemma3n gemma4'.split())


def engine_knows(architecture):
    """False when the chat engine on this PC is too old for this model family (its name is not in llama.dll)."""
    from integrated_runtime import resolve_path
    try:
        library=Path(resolve_path(Path(chosen_chat_engine() or 'llama-server.exe').with_name('llama.dll')))
        stamp=(str(library),library.stat().st_mtime_ns)
        if stamp not in _ENGINE_TEXT:_ENGINE_TEXT.clear();_ENGINE_TEXT[stamp]=library.read_bytes()
    except OSError:return True
    return str(architecture).encode('ascii','replace')+b'\0' in _ENGINE_TEXT[stamp]


_ENGINE_TEXT={}


def chat_architecture(model):
    if model.family is not Family.OTHER:return True
    return model.architecture in CHAT_ARCHITECTURES and engine_knows(model.architecture)


def _same_path(a,b):
    # Same file after resolving relative parts and links, ignoring case where the OS does.
    def norm(p):
        try:return os.path.normcase(str(Path(p).resolve()))
        except (OSError,RuntimeError,ValueError):return os.path.normcase(os.path.abspath(str(p)))
    return norm(a)==norm(b)


def discover_models(directory,cancel=None):
    """Bounded filename discovery in an explicit root; no import/load approval."""
    root=Path(directory)
    if not root.is_absolute() or '..' in root.parts or str(root).startswith(('\\\\','//')):raise ValueError('Choose an absolute local model directory.')
    try:is_directory=root.is_dir()
    except OSError:is_directory=False
    if not is_directory:raise ValueError('Model directory is missing.')
    for part in (root,*root.parents):
        try:st=part.lstat()
        except OSError:raise ValueError('Model directory is unreadable.') from None
        if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400:raise ValueError('Linked/reparse model directories require review.')
    pending=[(root,0)];paths=[];examined=0;started=time.monotonic();truncated=False
    from agent_workspace import WorkspaceAccess
    access=WorkspaceAccess(root)
    try:
        while pending and not truncated:
            parent,depth=pending.pop()
            # On Windows the existing handle adapter denies rename/deletion
            # of the opened root and ancestors while enumerating this path.
            if os.name!='nt':raise ValueError('Pinned directory discovery currently requires the Windows handle adapter; import files individually.')
            try:
                guard=access.descriptor(parent.relative_to(root).as_posix(),directory=True) if parent!=root else contextlib.nullcontext()
                with guard,os.scandir(parent) as entries:
                    for entry in entries:
                        if cancel and cancel.is_set():raise RuntimeError('Model discovery cancelled.')
                        examined+=1
                        if examined>2048 or len(paths)>=64 or time.monotonic()-started>3:truncated=True;break
                        try:st=entry.stat(follow_symlinks=False)
                        except OSError:continue
                        if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400:continue
                        if stat.S_ISDIR(st.st_mode) and depth<3:pending.append((Path(entry.path),depth+1))
                        elif stat.S_ISREG(st.st_mode) and entry.name.lower().endswith('.gguf'):paths.append(entry.path)
            except OSError:
                # An unreadable or private (PermissionError) subfolder is skipped; the root itself must be readable.
                if parent==root:raise ValueError('Model directory is unreadable.') from None
    finally:access.close()
    return {'paths':paths,'examined':examined,'truncated':truncated,'nativeCompatible':False,'scope':'Filename discovery only. Import individually for metadata inspection.'}


# Phase 2 (owner, 2026-11-26: "any PC"): what this PC has, which tier it is, which models suit it,
# and where its files come from. The downloads themselves run in download_manager.py.
GIB=1024**3
GPU_VENDORS={0x10DE:'NVIDIA',0x1002:'AMD',0x1022:'AMD',0x8086:'Intel',0x5143:'Qualcomm',0x4D4F4351:'Qualcomm'}
HF='https://huggingface.co/'
# Sizes and SHA-256 are the publishers' own (Hugging Face LFS / GitHub release digests, read 2026-11-26; the Qwen3.5
# and Gemma 4 rows and their vision parts read 2026-11-29). Every unsloth projector is called mmproj-F16.gguf, so each is
# saved as mmproj-<model>-F16.gguf beside its model: the runtime pairs a projector whose name contains the model's stem.
# Image, coding and small-model rows: read from Hugging Face 2026-12-15.
# The parts an image model needs beside its own file: the text encoder that reads the prompt and the VAE that draws the pixels.
QWEN3_4B_ENCODER={'role':'text encoder','file':'Qwen3-4B-Q4_K_M.gguf','url':HF+'unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf','bytes':2497281312,
                  'sha256':'f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a','setting':'flux_encoder'}
QWEN3_8B_ENCODER={'role':'text encoder','file':'Qwen3-8B-Q4_K_S.gguf','url':HF+'unsloth/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_S.gguf','bytes':4802012992,
                  'sha256':'a0f19938dcdc036ac66a817a34a694fc64d1e2301653a2aaa0380f35df3dcb3c','setting':'flux_encoder'}
FLUX2_VAE={'role':'picture decoder','file':'flux2-vae.safetensors','url':HF+'Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors','bytes':336213556,
           'sha256':'d64f3a68e1cc4f9f4e29b6e0da38a0204fe9a49f2d4053f0ec1fa1ca02f9c4b5','setting':'flux_vae'}
Z_IMAGE_VAE={'role':'picture decoder','file':'z-image-ae.safetensors','url':HF+'Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors','bytes':335304388,
             'sha256':'afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38','setting':'flux_vae'}
CATALOG=(
    {'id':'qwen3.5-2b','kind':'chat','name':'Qwen3.5 2B','file':'Qwen3.5-2B-Q4_K_M.gguf','url':HF+'unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf',
     'bytes':1280835840,'sha256':'aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223','ram':4,'vram':0,'caps':('chat', 'vision', 'reasoning'),'active':None,
     'blurb':'Small and quick; reads images too. For PCs with little memory',
     'extras':({'role':'vision','file':'mmproj-Qwen3.5-2B-F16.gguf','url':HF+'unsloth/Qwen3.5-2B-GGUF/resolve/main/mmproj-F16.gguf','bytes':668227264,
                'sha256':'7035e9cb8d7c6a9681d07eef9a364783e86ea4cd73faab2eabb4f43a101830c7'},)},
    {'id':'qwen3.5-4b','kind':'chat','name':'Qwen3.5 4B','file':'Qwen3.5-4B-Q4_K_M.gguf','url':HF+'unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf',
     'bytes':2740937888,'sha256':'00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4','ram':6,'vram':0,'caps':('chat', 'vision', 'reasoning'),'active':None,
     'blurb':'Everyday chat, writing and images; runs well without a graphics card',
     'extras':({'role':'vision','file':'mmproj-Qwen3.5-4B-F16.gguf','url':HF+'unsloth/Qwen3.5-4B-GGUF/resolve/main/mmproj-F16.gguf','bytes':672423616,
                'sha256':'cd88edcf8d031894960bb0c9c5b9b7e1fea6ebee02b9f7ce925a00d12891f864'},)},
    {'id':'qwen3.5-9b','kind':'chat','name':'Qwen3.5 9B','file':'Qwen3.5-9B-Q4_K_M.gguf','url':HF+'unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf',
     'bytes':5680522464,'sha256':'03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8','ram':8,'vram':6,'caps':('chat', 'vision', 'reasoning', 'coding'),'active':None,
     'blurb':'Strong all-rounder with vision; best with a 6 GB or larger graphics card',
     'extras':({'role':'vision','file':'mmproj-Qwen3.5-9B-F16.gguf','url':HF+'unsloth/Qwen3.5-9B-GGUF/resolve/main/mmproj-F16.gguf','bytes':918166080,
                'sha256':'f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f'},)},
    {'id':'gemma-4-e2b','kind':'chat','name':'Gemma 4 E2B','file':'gemma-4-E2B-it-Q4_K_M.gguf','url':HF+'unsloth/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-Q4_K_M.gguf',
     'bytes':3106738272,'sha256':'740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8','ram':6,'vram':0,'caps':('chat', 'vision', 'hearing'),'active':None,
     'blurb':'Light model that also hears speech, for Live Voice on smaller PCs',
     'extras':({'role':'vision','file':'mmproj-gemma-4-E2B-it-F16.gguf','url':HF+'unsloth/gemma-4-E2B-it-GGUF/resolve/main/mmproj-F16.gguf','bytes':985654080,
                'sha256':'140be8d7849741f88c50757d529b84373ee8e27052cc2236855b537f4a8215fa'},)},
    {'id':'gemma-4-e4b','kind':'chat','name':'Gemma 4 E4B','file':'gemma-4-E4B-it-Q4_K_M.gguf','url':HF+'unsloth/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-Q4_K_M.gguf',
     'bytes':4977171584,'sha256':'85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87','ram':8,'vram':0,'caps':('chat', 'vision', 'hearing'),'active':None,
     'blurb':'Hears speech and reads images; the Live Voice and Assistant model',
     'extras':({'role':'vision','file':'mmproj-gemma-4-E4B-it-F16.gguf','url':HF+'unsloth/gemma-4-E4B-it-GGUF/resolve/main/mmproj-F16.gguf','bytes':990372672,
                'sha256':'ddf46c21d7078e95338cfc22306b19b276a29a5ad089023449dd54d4b6170a51'},)},
    {'id':'gemma-4-26b-a4b','kind':'chat','name':'Gemma 4 26B A4B','file':'gemma-4-26B-A4B-it-UD-Q4_K_M.gguf','url':HF+'unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/gemma-4-26B-A4B-it-UD-Q4_K_M.gguf',
     'bytes':16947541728,'sha256':'f2c28b3dc4776931ac6f879e11f203dec637ea0f14267a86ec8f6165f63f293f','ram':24,'vram':0,'caps':('chat', 'vision', 'reasoning'),'active':4,
     'blurb':'Large mixture-of-experts model: only 4B active, so it stays quick; needs 24 GB of RAM',
     'extras':({'role':'vision','file':'mmproj-gemma-4-26B-A4B-it-UD-F16.gguf','url':HF+'unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/mmproj-F16.gguf','bytes':1193058784,
                'sha256':'418a6d8723067cd712235facbbc5cba6c8fbbd413fc1292d2aace5a027d5a42f'},)},
    {'id':'qwen3.5-27b','kind':'chat','name':'Qwen3.5 27B','file':'Qwen3.5-27B-Q4_K_M.gguf','url':HF+'unsloth/Qwen3.5-27B-GGUF/resolve/main/Qwen3.5-27B-Q4_K_M.gguf',
     'bytes':16740812704,'sha256':'84b5f7f112156d63836a01a69dc3f11a6ba63b10a23b8ca7a7efaf52d5a2d806','ram':24,'vram':18,'caps':('chat', 'vision', 'reasoning', 'coding'),'active':None,
     'blurb':'Strongest dense model here; needs a graphics card with 20 GB or more',
     'extras':({'role':'vision','file':'mmproj-Qwen3.5-27B-F16.gguf','url':HF+'unsloth/Qwen3.5-27B-GGUF/resolve/main/mmproj-F16.gguf','bytes':927607040,
                'sha256':'458bc46d8f275866fde5d88c9c554d9d462a6e8e3a028090d9850e17ab6a1217'},)},
    {'id':'qwen3.5-35b-a3b','kind':'chat','name':'Qwen3.5 35B A3B','file':'Qwen3.5-35B-A3B-Q4_K_M.gguf','url':HF+'unsloth/Qwen3.5-35B-A3B-GGUF/resolve/main/Qwen3.5-35B-A3B-Q4_K_M.gguf',
     'bytes':22016023168,'sha256':'3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375','ram':32,'vram':0,'caps':('chat', 'vision', 'reasoning', 'coding'),'active':3,
     'blurb':'Large mixture-of-experts model: only 3B active, so it runs well split across graphics card and RAM; needs 32 GB',
     'extras':({'role':'vision','file':'mmproj-Qwen3.5-35B-A3B-F16.gguf','url':HF+'unsloth/Qwen3.5-35B-A3B-GGUF/resolve/main/mmproj-F16.gguf','bytes':899283648,
                'sha256':'a516ab92e8240da4734d68352bdfba84c16e830ee40010b8fac80d69c77272ff'},)},
    {'id':'gpt-oss-20b','kind':'chat','name':'gpt-oss 20B','file':'gpt-oss-20b-MXFP4.gguf','url':HF+'ggml-org/gpt-oss-20b-GGUF/resolve/main/gpt-oss-20b-MXFP4.gguf',
     'bytes':12109566624,'sha256':'27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901','ram':16,'vram':0,'caps':('chat','reasoning','coding'),'active':3.6,
     'blurb':'Deep reasoning with adjustable effort; needs 16 GB of RAM, faster with a graphics card'},
    {'id':'ministral-3-3b','kind':'chat','name':'Ministral 3 3B','file':'Ministral-3-3B-Instruct-2512-Q4_K_M.gguf','url':HF+'unsloth/Ministral-3-3B-Instruct-2512-GGUF/resolve/main/Ministral-3-3B-Instruct-2512-Q4_K_M.gguf',
     'bytes':2146497824,'sha256':'fd46fc371ff0509bfa8657ac956b7de8534d7d9baaa4947975c0648c3aa397f4','ram':6,'vram':0,'caps':('chat', 'vision'),'active':None,
     'blurb':'Small and quick, good at European languages; reads images',
     'extras':({'role':'vision','file':'mmproj-Ministral-3-3B-Instruct-2512-F16.gguf','url':HF+'unsloth/Ministral-3-3B-Instruct-2512-GGUF/resolve/main/mmproj-F16.gguf','bytes':840296608,
                'sha256':'5ddb0f568242657aa527c6dadafd5d0fd55438d68d7b40830dc502b8d7231b88'},)},
    {'id':'ministral-3-8b','kind':'chat','name':'Ministral 3 8B','file':'Ministral-3-8B-Instruct-2512-Q4_K_M.gguf','url':HF+'unsloth/Ministral-3-8B-Instruct-2512-GGUF/resolve/main/Ministral-3-8B-Instruct-2512-Q4_K_M.gguf',
     'bytes':5198386720,'sha256':'5dbc3647eb563b9f8d3c70ec3d906cce84b86bb35c5e0b8a36e7df3937ab7174','ram':8,'vram':6,'caps':('chat', 'vision'),'active':None,
     'blurb':'Balanced writer that answers without long thinking; reads images',
     'extras':({'role':'vision','file':'mmproj-Ministral-3-8B-Instruct-2512-F16.gguf','url':HF+'unsloth/Ministral-3-8B-Instruct-2512-GGUF/resolve/main/mmproj-F16.gguf','bytes':857077920,
                'sha256':'35f84351450a8935b4bb8f683c123f9a4949699baaf9e206db7816cd7b78f74d'},)},
    {'id':'ministral-3-14b','kind':'chat','name':'Ministral 3 14B','file':'Ministral-3-14B-Instruct-2512-Q4_K_M.gguf','url':HF+'unsloth/Ministral-3-14B-Instruct-2512-GGUF/resolve/main/Ministral-3-14B-Instruct-2512-Q4_K_M.gguf',
     'bytes':8239067840,'sha256':'76ce697c065f2e40f1e8e958118b02cab38e2c10a6015f7d7908036a292dc8c8','ram':16,'vram':10,'caps':('chat', 'vision'),'active':None,
     'blurb':'Stronger writing for graphics cards with 12 GB',
     'extras':({'role':'vision','file':'mmproj-Ministral-3-14B-Instruct-2512-F16.gguf','url':HF+'unsloth/Ministral-3-14B-Instruct-2512-GGUF/resolve/main/mmproj-F16.gguf','bytes':878053536,
                'sha256':'b0d2d17d39fa1fff5c1177b672c351cac55fb15b9794f03a8a551df185bffc10'},)},
    {'id':'gemma-4-12b','kind':'chat','name':'Gemma 4 12B','file':'gemma-4-12b-it-Q4_K_M.gguf','url':HF+'unsloth/gemma-4-12b-it-GGUF/resolve/main/gemma-4-12b-it-Q4_K_M.gguf',
     'bytes':7121861440,'sha256':'0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42','ram':16,'vram':8,'caps':('chat', 'vision', 'reasoning'),'active':None,
     'blurb':'A step up from E4B for graphics cards with 10 GB or more',
     'extras':({'role':'vision','file':'mmproj-gemma-4-12b-it-F16.gguf','url':HF+'unsloth/gemma-4-12b-it-GGUF/resolve/main/mmproj-F16.gguf','bytes':175115840,
                'sha256':'91f086971e56d7a7d8d39e271873fccdb49541bd259d6e02c401a4f1cb7a219e'},)},
    {'id':'lfm2.5-8b-a1b','kind':'chat','name':'LFM2.5 8B A1B','file':'LFM2.5-8B-A1B-UD-Q4_K_M.gguf','url':HF+'unsloth/LFM2.5-8B-A1B-GGUF/resolve/main/LFM2.5-8B-A1B-UD-Q4_K_M.gguf',
     'bytes':5322223200,'sha256':'e2c8350d5e6e7c633b2ba4e20805a2c86bc46884cd285e8f3fe36ad917b772c7','ram':8,'vram':0,'caps':('chat',),'active':1,
     'blurb':'Mixture of experts with 1B active: quick even on the processor'},
    {'id':'phi-4-mini','kind':'chat','name':'Phi-4 mini','file':'Phi-4-mini-instruct-Q4_K_M.gguf','url':HF+'unsloth/Phi-4-mini-instruct-GGUF/resolve/main/Phi-4-mini-instruct-Q4_K_M.gguf',
     'bytes':2491874272,'sha256':'88c00229914083cd112853aab84ed51b87bdf6b9ce42f532d8c85c7c63b1730a','ram':6,'vram':0,'caps':('chat', 'coding'),'active':None,
     'blurb':'Small model with strong maths and logic for its size'},
    {'id':'granite-4.1-8b','kind':'chat','name':'Granite 4.1 8B','file':'granite-4.1-8b-Q4_K_M.gguf','url':HF+'unsloth/granite-4.1-8b-GGUF/resolve/main/granite-4.1-8b-Q4_K_M.gguf',
     'bytes':5347915136,'sha256':'0f45c1af986e9900bb3b6ba46a25937e1bb80426935bc242d88c9ca90e9f5c88','ram':8,'vram':6,'caps':('chat', 'coding'),'active':None,
     'blurb':'Business writing, summaries and structured answers'},
    {'id':'qwen2.5-coder-7b','kind':'chat','name':'Qwen2.5 Coder 7B','file':'Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf','url':HF+'unsloth/Qwen2.5-Coder-7B-Instruct-GGUF/resolve/main/Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf',
     'bytes':4683073504,'sha256':'9a961bb225cb2b9fd84b2297df0d53089895c049d7d9dc5f5f8aebbcd3247872','ram':8,'vram':6,'caps':('chat', 'coding'),'active':None,
     'blurb':'Writes and explains code on a 6 GB graphics card'},
    {'id':'qwen3-coder-30b-a3b','kind':'chat','name':'Qwen3 Coder 30B A3B','file':'Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf','url':HF+'unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf',
     'bytes':18556689568,'sha256':'fadc3e5f8d42bf7e894a785b05082e47daee4df26680389817e2093056f088ad','ram':32,'vram':0,'caps':('chat', 'coding'),'active':3,
     'blurb':'Strong coding model; only 3B active, so it splits well; needs 32 GB of RAM'},
    {'id':'flux2-klein-4b','kind':'image','name':'FLUX.2 klein 4B','file':'flux-2-klein-4b-Q4_K_M.gguf','url':HF+'unsloth/FLUX.2-klein-4B-GGUF/resolve/main/flux-2-klein-4b-Q4_K_M.gguf',
     'bytes':2604311104,'sha256':'0b25d143c8469b342bc5af3bce92b783bf6b0636d285f7b2f75e38af63af9a15','ram':8,'vram':4,'caps':('image','edit'),
     'blurb':'Makes and edits pictures in 4 steps; made for graphics cards with 6 GB','extras':(QWEN3_4B_ENCODER,FLUX2_VAE)},
    {'id':'flux2-klein-9b','kind':'image','name':'FLUX.2 klein 9B','file':'flux-2-klein-9b-Q4_K_M.gguf','url':HF+'unsloth/FLUX.2-klein-9B-GGUF/resolve/main/flux-2-klein-9b-Q4_K_M.gguf',
     'bytes':5673900320,'sha256':'23cadc53168a1b9c607a79d2b8cf942deeb0b48dcdb6024bf757360c7a746c19','ram':15,'vram':7.5,'caps':('image','edit'),
     'blurb':'Best pictures and edits here; for 8 GB graphics cards. The publisher allows non-commercial use only','extras':(QWEN3_8B_ENCODER,FLUX2_VAE)},
    {'id':'z-image-turbo','kind':'image','name':'Z-Image Turbo','file':'z-image-turbo-Q4_K_M.gguf','url':HF+'unsloth/Z-Image-Turbo-GGUF/resolve/main/z-image-turbo-Q4_K_M.gguf',
     'bytes':3850130496,'sha256':'4ab6bceb1f0b82c9e725f123848018eac662a6fc1d467c019e13e701afb7b55c','ram':12,'vram':5.5,'caps':('image',),
     'blurb':'Realistic photos and readable text in pictures, in 8 steps. Makes new pictures only, no edits','extras':(QWEN3_4B_ENCODER,Z_IMAGE_VAE)},
    {'id':'whisper-large-v3','kind':'voice','name':'Whisper large-v3','file':'ggml-large-v3-q5_0.bin','url':HF+'ggerganov/whisper.cpp/resolve/main/ggml-large-v3-q5_0.bin',
     'bytes':1081140203,'sha256':'d75795ecff3f83b5faa89d1900604ad8c780abd5739fae406de19f23ecd98ad1','ram':3,'vram':2,'blurb':'Most accurate voice input, also across the room; needs an NVIDIA graphics card'},
    {'id':'whisper-large-v3-turbo','kind':'voice','name':'Whisper large-v3 turbo','file':'ggml-large-v3-turbo-q5_0.bin','url':HF+'ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin',
     'bytes':574041195,'sha256':'394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2','ram':2,'vram':2,'blurb':'Fast, accurate voice input on an NVIDIA graphics card; comes with the installer'},
    {'id':'whisper-small','kind':'voice','name':'Whisper small','file':'ggml-small-q5_1.bin','url':HF+'ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin',
     'bytes':190085487,'sha256':'ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb','ram':1,'vram':0,'blurb':'Quick voice input without an NVIDIA graphics card; understands Hindi and other languages; comes with the app'},
    {'id':'whisper-small-en','kind':'voice','name':'Whisper small (English)','file':'ggml-small.en-q5_1.bin','url':HF+'ggerganov/whisper.cpp/resolve/main/ggml-small.en-q5_1.bin',
     'bytes':190098681,'sha256':'bfdff4894dcb76bbf647d56263ea2a96645423f1669176f4844a1bf8e478ad30','ram':1,'vram':0,'blurb':'Accurate English voice input on the processor alone'},
    {'id':'whisper-base-en','kind':'voice','name':'Whisper base (English)','file':'ggml-base.en-q5_1.bin','url':HF+'ggerganov/whisper.cpp/resolve/main/ggml-base.en-q5_1.bin',
     'bytes':59721011,'sha256':'4baf70dd0d7c4247ba2b81fafd9c01005ac77c2f9ef064e00dcf195d0e2fdd2f','ram':1,'vram':0,'blurb':'Fastest voice input, for slower processors'},
    {'id':'whisper-tiny-en','kind':'wake','name':'“Hey Studio” wake word','file':'ggml-tiny.en-q8_0.bin','url':HF+'ggerganov/whisper.cpp/resolve/main/ggml-tiny.en-q8_0.bin',
     'bytes':43550795,'sha256':'5bc2b3860aa151a4c6e7bb095e1fcce7cf12c7b020ca08dcec0c6d018bb7dd94','ram':1,'vram':0,'blurb':'Listens for “Hey Studio” on the processor; comes with the app'},
    {'id':'llama-vulkan','kind':'engine','name':'AMD and Intel graphics support','file':'llama-b12780-bin-win-vulkan-x64.zip','folder':'llama-vulkan-b12780',
     'url':'https://github.com/ggml-org/llama.cpp/releases/download/b12780/llama-b12780-bin-win-vulkan-x64.zip',
     'bytes':39192861,'sha256':'113ab081025931f43f63e5adee78eccdecb2019dbe874a34a6a3e85e468db647','ram':0,'vram':0,'blurb':'Runs chat on AMD or Intel graphics cards and on processors without AVX2 (llama.cpp Vulkan build b12780)'},
)
KIND_FOLDER={'chat':'Chat','voice':'Whisper','wake':'Whisper','engine':'Engines','image':'Image'}
DOWNLOAD_HOSTS=('huggingface.co','.huggingface.co','.hf.co','github.com','.githubusercontent.com')


def models_root():
    from integrated_runtime import APP_DIR
    return Path(APP_DIR).parent/'Models'


def catalog_entry(entry_id):
    for entry in CATALOG:
        if entry['id']==entry_id:return entry
    raise ValueError('Unknown recommended model.')


def _gpus():
    """Graphics adapters from DXGI (any vendor). Software adapters are left out."""
    if os.name!='nt':return []
    import ctypes
    class GUID(ctypes.Structure):
        _fields_=[('a',ctypes.c_ulong),('b',ctypes.c_ushort),('c',ctypes.c_ushort),('d',ctypes.c_ubyte*8)]
    class DESC1(ctypes.Structure):
        _fields_=[('Description',ctypes.c_wchar*128),('VendorId',ctypes.c_uint),('DeviceId',ctypes.c_uint),('SubSysId',ctypes.c_uint),('Revision',ctypes.c_uint),
                  ('DedicatedVideoMemory',ctypes.c_size_t),('DedicatedSystemMemory',ctypes.c_size_t),('SharedSystemMemory',ctypes.c_size_t),
                  ('LuidLow',ctypes.c_ulong),('LuidHigh',ctypes.c_long),('Flags',ctypes.c_uint)]
    def method(obj,index,*types):
        table=ctypes.cast(ctypes.cast(obj,ctypes.POINTER(ctypes.c_void_p))[0],ctypes.POINTER(ctypes.c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,*types)(table[index])
    iid=GUID(0x770aae78,0xf26f,0x4dba,(ctypes.c_ubyte*8)(0xa8,0x29,0x25,0x3c,0x83,0xd1,0xb3,0x87))  # IDXGIFactory1
    factory=ctypes.c_void_p()
    try:
        if ctypes.WinDLL('dxgi').CreateDXGIFactory1(ctypes.byref(iid),ctypes.byref(factory))!=0 or not factory:return []
    except OSError:return []
    found=[]
    try:
        for index in range(16):
            adapter=ctypes.c_void_p()
            if method(factory,12,ctypes.c_uint,ctypes.POINTER(ctypes.c_void_p))(factory,index,ctypes.byref(adapter))!=0:break  # EnumAdapters1
            try:
                desc=DESC1()
                if method(adapter,10,ctypes.POINTER(DESC1))(adapter,ctypes.byref(desc))!=0:continue  # GetDesc1
                if desc.Flags&2 or desc.VendorId==0x1414:continue
                found.append({'name':desc.Description.strip()[:120],'vendor':GPU_VENDORS.get(desc.VendorId,'Other'),
                              'vramBytes':int(desc.DedicatedVideoMemory),'sharedBytes':int(desc.SharedSystemMemory)})
            finally:method(adapter,2)(adapter)
    finally:method(factory,2)(factory)
    for gpu in found:gpu['integrated']=gpu['vramBytes']<2*GIB
    return found


# U4 (2026-12-01): files only an NVIDIA graphics card uses (1.8 GB of the 2.8 GB install). The public download always
# carries them (owner: no optional packs; tools/make_release_zip.py checks); every engine loads its GPU backend as a
# separate DLL, so an install missing them still runs chat, speech and images on the processor and says to reinstall.
NVIDIA_PACK=('ggml-cuda.dll','cublas64_12.dll','cublasLt64_12.dll','cudart64_12.dll','whisper/ggml-cuda.dll',
             'whisper/nvrtc64_120_0.dll','whisper/nvrtc-builtins64_124.dll','stable-diffusion/ggml-cuda.dll')


def nvidia_pack_installed(app_dir=None):
    """False only for an installed app folder (it has llama-server.exe) that is missing a pack file."""
    if app_dir is None:
        from integrated_runtime import APP_DIR as app_dir
    app_dir=Path(app_dir)
    if not (app_dir/'llama-server.exe').is_file():return True
    return all((app_dir/name).is_file() for name in NVIDIA_PACK)


def cpu_has_avx2():
    """True when the processor can run the bundled chat engine: its single CPU library needs AVX2, FMA and F16C
    (ggml_cpu_has_* of Application/ggml-cpu.dll, 2026-12-01), i.e. Intel 2013+ / AMD 2015+. Many Celeron, Pentium
    Silver/Gold and Atom laptops lack AVX2; they need the official engine, which picks among 15 CPU builds."""
    if os.name!='nt':return True
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))  # PF_AVX2_INSTRUCTIONS_AVAILABLE
    except (OSError,AttributeError):
        return True


def _cpu():
    name='';cores=None;threads=os.cpu_count() or 1
    if os.name=='nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                name=' '.join(str(winreg.QueryValueEx(key,'ProcessorNameString')[0]).split())[:120]
        except OSError:pass
        try:
            import ctypes
            length=ctypes.c_ulong(0);kernel=ctypes.windll.kernel32
            kernel.GetLogicalProcessorInformation(None,ctypes.byref(length))
            buffer=(ctypes.c_ubyte*length.value)()
            if length.value and kernel.GetLogicalProcessorInformation(buffer,ctypes.byref(length)):
                size=8+4+4+16 if ctypes.sizeof(ctypes.c_void_p)==8 else 4+4+16
                offset=ctypes.sizeof(ctypes.c_void_p)
                # SYSTEM_LOGICAL_PROCESSOR_INFORMATION.Relationship 0 = RelationProcessorCore
                cores=sum(1 for start in range(0,length.value-size+1,size) if int.from_bytes(bytes(buffer[start+offset:start+offset+4]),'little')==0) or None
        except (OSError,AttributeError,ValueError):pass
    return {'name':name or 'Unknown processor','cores':cores or max(1,threads//2),'threads':threads,'avx2':cpu_has_avx2()}


_HARDWARE_CACHE={}


def detect_hardware(*,gpus_fn=None,cpu_fn=None,memory_fn=None,cuda_free_fn=None,disk_fn=None,refresh=False):
    """CPU, RAM, every graphics card with its video memory, CUDA/Vulkan drivers and free disk space.
    Uses Windows' own interfaces only; nothing is installed and nothing leaves the PC."""
    import shutil
    from integrated_runtime import physical_memory_status,available_cuda_memory
    if refresh or gpus_fn or cpu_fn or 'fixed' not in _HARDWARE_CACHE:
        system=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'
        fixed={'cpu':(cpu_fn or _cpu)(),'gpus':(gpus_fn or _gpus)(),
               'cudaDriver':(system/'nvcuda.dll').is_file(),'vulkanDriver':(system/'vulkan-1.dll').is_file(),
               'nvidiaPack':nvidia_pack_installed()}
        if gpus_fn or cpu_fn:return _hardware_now(fixed,memory_fn or physical_memory_status,cuda_free_fn or available_cuda_memory,disk_fn or shutil.disk_usage)
        _HARDWARE_CACHE['fixed']=fixed
    return _hardware_now(_HARDWARE_CACHE['fixed'],memory_fn or physical_memory_status,cuda_free_fn or available_cuda_memory,disk_fn or shutil.disk_usage)


def _hardware_now(fixed,memory_fn,cuda_free_fn,disk_fn):
    memory=memory_fn() or {}
    root=models_root()
    try:free=int(disk_fn(str(root if root.exists() else root.parent)).free)
    except OSError:free=None
    nvidia=any(g['vendor']=='NVIDIA' for g in fixed['gpus'])
    try:cuda_free=cuda_free_fn() if nvidia and fixed['cudaDriver'] else None
    except Exception:cuda_free=None
    return {**fixed,'gpus':[dict(g) for g in fixed['gpus']],'ram':{'total':memory.get('total'),'available':memory.get('available')},
            'cuda':nvidia and fixed['cudaDriver'],'cudaFreeVram':cuda_free,'disk':{'path':str(root),'free':free}}


def vulkan_engine_path():
    """llama-server.exe from the approved Vulkan download, when it was installed."""
    entry=catalog_entry('llama-vulkan')
    server=models_root()/'Engines'/entry['folder']/'llama-server.exe'
    return server if server.is_file() else None


def installed_path(entry,root=None):
    root=root or models_root()
    if entry['kind']=='engine':
        server=root/'Engines'/entry['folder']/'llama-server.exe'
        return str(server) if server.is_file() else ''
    folder=root/KIND_FOLDER[entry['kind']]
    try:
        names={p.name.casefold():p for p in folder.iterdir() if p.is_file()}
    except OSError:return ''
    found=names.get(entry['file'].casefold())
    return str(found) if found else ''


def extra_entries(entry):
    """The extra files of a catalog entry (a vision projector) as downloadable entries of their own."""
    return [{**extra,'id':f"{entry['id']}:{extra['role']}",'kind':entry['kind'],'name':f"{entry['name']} {extra['role']} part"}
            for extra in entry.get('extras',())]


def image_settings(entry):
    """An image model is three files that belong together: the settings change together."""
    return {'flux_model':entry['file'],**{x['setting']:x['file'] for x in entry.get('extras',())}}


def image_entry(path):
    """The catalog entry whose text encoder and decoder an image model file works with."""
    from hub_library import image_family
    family=image_family(Path(path).stem)
    return catalog_entry(family) if family else None


def installed_models(config,root=None):
    """Every model file in the app's own Models folder, what uses it now, and what deleting it would free."""
    from integrated_runtime import resolve_path
    root=root or models_root();rows=[]
    used={'chat':'gpt_oss_gguf','assistant':'assistant_model','voice':'voice_model_path','images':'flux_model'}
    def uses(path):
        found=[]
        for role,key in used.items():
            try:
                if config.get(key) and _same_path(resolve_path(config[key]),path):found.append(role)
            except (OSError,TypeError,ValueError):continue
        return found
    shared={x['file'].casefold() for e in CATALOG for x in e.get('extras',()) if x.get('setting')}
    for folder,kind,pattern in (('Chat','chat','*.gguf'),('Image','image','*.gguf'),('Whisper','voice','*.bin')):
        for path in sorted((root/folder).glob(pattern)):
            name=path.name.casefold()
            if name.startswith('mmproj') or kind=='image' and name in shared:continue
            entry=next((e for e in CATALOG if e['file'].casefold()==name),None)
            if entry and entry['kind']=='wake':continue
            try:parts=model_files(path,root);size=sum(p.stat().st_size for p in parts)
            except (OSError,ValueError):continue
            rows.append({'path':str(path),'file':path.name,'name':entry['name'] if entry else path.stem,'kind':kind,'bytes':size,'uses':uses(path),
                         'parts':len(parts),'usable':kind!='image' or image_entry(path) is not None})
    return rows


def download_files(entry,root=None):
    """The files of a catalog entry that are not on this PC yet, in the form download_manager takes."""
    root=root or models_root();folder=KIND_FOLDER[entry['kind']];keep=('file','url','bytes','sha256')
    rows=[] if installed_path(entry,root) else [{**{k:entry[k] for k in keep},'folder':folder,**({'engine':entry['id']} if entry['kind']=='engine' else {})}]
    return rows+[{**{k:x[k] for k in keep},'folder':folder} for x in extra_entries(entry) if not extra_installed(x,root)]


def finish_download(job,paths,library,config,save,choose_chat=True):
    """After a download: register a chat model, and put the model to work where nothing usable is chosen yet (a fresh PC).
    An existing choice is never replaced. Returns one line for the download list."""
    from integrated_runtime import resolve_path
    def ready(key):
        try:return bool(config.get(key)) and Path(resolve_path(config[key])).is_file()
        except (OSError,TypeError,ValueError):return False
    entry=next((e for e in CATALOG if e['id']==job['key']),None);chosen={};uses=[]
    if job['kind']=='chat':
        details=library.import_file(paths[0] if entry is None or installed_path(entry)=='' else installed_path(entry))['details']
        if not details.get('selectable'):return 'Downloaded. This version of Offline Studio cannot chat with it yet.'
        if choose_chat and not ready('gpt_oss_gguf'):
            chosen.update(chat_backend='bundled',gpt_oss_gguf=paths[0] if entry is None else installed_path(entry),chat_model=details['name']);uses.append('chat, Live Voice and the Assistant')
    elif job['kind']=='voice' and entry and not ready('voice_model_path'):chosen['voice_model_path']=entry['file'];uses.append('voice input')
    elif job['kind']=='image' and not all(ready(k) for k in ('flux_model','flux_encoder','flux_vae')):
        chosen.update(image_settings(entry or catalog_entry(job['use'])));uses.append('images')
        if not entry:chosen['flux_model']=Path(paths[0]).name
    if chosen:save(chosen)
    return 'Ready. Now used for '+uses[0]+'.' if uses else 'Ready to use.'


def model_files(path,root=None):
    """The files that go when a model is deleted: itself, its own vision part, and image parts no other model needs."""
    root=(root or models_root()).resolve();main=Path(path).resolve()
    if root not in main.parents or not main.is_file() or main.parent==root:raise ValueError('Only models in Offline Studio’s own Models folder can be deleted here.')
    gone=[main]
    if main.parent.name.casefold()=='chat':
        stem=re.sub(r'[-_.](?:UD-)?(?:I?Q\d\w*|BF16|F16|MXFP4)$','',main.stem,flags=re.I).casefold()
        others=[p for p in main.parent.glob('*.gguf') if p!=main and not p.name.lower().startswith('mmproj') and stem in p.name.casefold()]
        if not others:gone+=[p for p in main.parent.glob('mmproj*.gguf') if p.stem.casefold() in (f'mmproj-{stem}-f16',f'mmproj-{stem}')]
    if main.parent.name.casefold()=='image':
        shared={x['file'].casefold() for e in CATALOG for x in e.get('extras',()) if x.get('setting')}
        models=[p for p in main.parent.glob('*.gguf') if p!=main and p.name.casefold() not in shared]
        entry=next((e for e in CATALOG if e['kind']=='image' and e['file'].casefold()==main.name.casefold()),None)
        if entry:
            needed={x['file'].casefold() for e in CATALOG if e['kind']=='image' and e is not entry and any(p.name.casefold()==e['file'].casefold() for p in models) for x in e['extras']}
            # A version this catalog does not know may share them too: then they stay.
            unknown=any(all(p.name.casefold()!=e['file'].casefold() for e in CATALOG) for p in models)
            if not unknown:gone+=[p for x in entry['extras'] if x['file'].casefold() not in needed and (p:=main.parent/x['file']).is_file()]
    return gone


def recycle(paths):
    """Move files to the Windows Recycle Bin. Returns the ones that could not be moved."""
    from PySide6.QtCore import QFile
    return [str(p) for p in paths if not (QFile.supportsMoveToTrash() and QFile(str(p)).moveToTrash())]


def extra_installed(extra,root=None):
    """A projector counts as installed under its catalog name, or as a same-size mmproj file the owner already has in
    Chat or Vision (the Qwen3.5 9B one was installed as Vision/mmproj-F16.gguf). The runtime still reviews the pair."""
    root=root or models_root()
    if extra.get('setting'):
        path=root/KIND_FOLDER['image']/extra['file']
        return str(path) if path.is_file() else ''
    for folder in (root/'Chat',root/'Vision'):
        try:
            for path in folder.iterdir():
                if not path.is_file():continue
                if path.name.casefold()==extra['file'].casefold():return str(path)
                if path.name.lower().startswith('mmproj') and path.suffix.lower()=='.gguf' and path.stat().st_size==extra['bytes']:return str(path)
        except OSError:continue
    return ''


def fit_for(entry,tier):
    """How a chat model would run on this PC: fully on the graphics card, split with RAM, on the processor, or not at all.
    Need = weights x 1.1 + 0.8 GB for a 4k context and the runtime; the vision part loads only for image questions."""
    ram,vram=tier.get('ramBytes') or 0,tier.get('vramBytes') or 0
    if entry['kind']=='image':
        # sd-cli keeps the picture model on the card and moves the encoder and the rest through RAM or the disk.
        if not (tier.get('image') or {}).get('ok'):return {'level':'too-large','label':'Needs an NVIDIA graphics card with about 6 GB','speed':''}
        if ram and ram<entry['ram']*GIB*.9:return {'level':'too-large','label':'Needs more memory than this PC has','speed':''}
        if vram>=entry['bytes']+1.8*GIB and vram>=entry['vram']*GIB*.95:return {'level':'gpu','label':'Runs on your graphics card','speed':'Fast'}
        return {'level':'hybrid','label':'Splits between graphics card and memory','speed':'Slower'}
    if entry['kind']!='chat':return None
    need=entry['bytes']*1.1+0.8*GIB
    moe=bool(entry.get('active'))
    if vram and need<=vram*0.95:
        return {'level':'gpu','label':'Runs fully on your graphics card','speed':'Fast'}
    if vram and (not ram or need<=vram+ram*0.6):
        return {'level':'hybrid','label':'Splits between graphics card and memory','speed':'Good speed' if moe else 'Slower'}
    if not ram or need<=ram*0.7:
        quick=moe or entry['bytes']<3.5*GIB
        return {'level':'cpu','label':'Runs on the processor','speed':'Usable speed' if quick else 'Slow'}
    return {'level':'too-large','label':'Too large for this PC','speed':''}


def hardware_tier(hw):
    """Sort a PC into a tier and pick the chat engine, chat model, voice model and image support for it."""
    ram=(hw.get('ram') or {}).get('total') or 0;ram_gb=ram/GIB
    gpus=hw.get('gpus') or []
    # Without the NVIDIA files the card cannot be used: recommend for the processor and say to reinstall.
    nvidia=max((g['vramBytes'] for g in gpus if g['vendor']=='NVIDIA'),default=0) if hw.get('cuda') and hw.get('nvidiaPack',True) else 0
    other=max((g['vramBytes'] for g in gpus if g['vendor'] in {'AMD','Intel'} and not g.get('integrated')),default=0) if hw.get('vulkanDriver') else 0
    if nvidia>=2*GIB:accelerator,vram='cuda',nvidia
    elif other>=2*GIB:accelerator,vram='vulkan',other
    else:accelerator,vram='cpu',0
    vram_gb=vram/GIB
    if ram_gb and ram_gb<7:tier,label='minimal','Low memory'
    elif accelerator=='cpu':tier,label=('cpu-low','Processor only') if ram_gb<12 else ('cpu','Processor only, plenty of RAM')
    elif vram_gb<5.5:tier,label='gpu-small','Small graphics card'
    elif vram_gb<11.5:tier,label='gpu-mid','Mid-range graphics card'
    else:tier,label='gpu-high','Strong graphics card'
    # 2026-11-29: Qwen3.5 (vision built in) replaces the Qwen3 rows; a mid-range card runs Qwen3.5 9B fully on the GPU,
    # which is what the owner chose for typed chat. gpt-oss 20B stays the pick for big-RAM PCs without a strong card.
    if tier=='minimal':chat='qwen3.5-2b'
    elif tier=='gpu-high':chat='qwen3.5-27b' if vram_gb>=18 else 'gpt-oss-20b'
    # The 9B needs 6.2 GB of graphics memory on its own, before speech (measured 2026-12-01): a 6 GB card gets the 4B.
    elif tier=='gpu-mid':chat='qwen3.5-9b' if vram_gb>=7.5 else 'qwen3.5-4b'
    elif accelerator=='cpu' and ram_gb>=23:chat='gpt-oss-20b'
    else:chat='qwen3.5-4b'
    # Live Voice and the Assistant use the chat model, with the speech models that ship with the app (owner
    # 2026-12-15: a second 5 GB voice model is too heavy for most laptops). Gemma 4 stays a choice in the catalog.
    voice='whisper-large-v3-turbo' if accelerator=='cuda' else 'whisper-small'
    if accelerator=='cuda' and vram_gb>=5.5:image={'ok':True,'reason':'Your NVIDIA graphics card can make images.'}
    elif accelerator=='cuda':image={'ok':False,'reason':'Image generation needs an NVIDIA graphics card with about 6 GB of video memory.'}
    elif hw.get('cuda') and not hw.get('nvidiaPack',True):image={'ok':False,'reason':'Some of Offline Studio’s NVIDIA files are missing; download it again to make images on your graphics card.'}
    else:image={'ok':False,'reason':'Image generation needs an NVIDIA graphics card; on this PC it is very slow.'}
    image_model=('flux2-klein-9b' if vram_gb>=7.5 and (not ram_gb or ram_gb>=14.5) else 'flux2-klein-4b') if image['ok'] else ''
    gpu_name=next((g['name'] for g in gpus if g['vramBytes']==vram),'') if vram else ''
    engine={'cuda':'NVIDIA graphics card (CUDA)','vulkan':'AMD or Intel graphics card (Vulkan)','cpu':'Processor'}[accelerator]
    return {'tier':tier,'label':label,'accelerator':accelerator,'engine':engine,'gpu':gpu_name,'vramBytes':vram,'ramBytes':ram,
            'chat':chat,'voiceChat':chat,'voice':voice,'image':image,'imageModel':image_model,'needsVulkanEngine':accelerator=='vulkan',
            'needsCpuEngine':(hw.get('cpu') or {}).get('avx2') is False,
            'needsNvidiaPack':bool(hw.get('cuda')) and not hw.get('nvidiaPack',True)}


def recommendations(hw=None,root=None):
    hw=hw or detect_hardware();tier=hardware_tier(hw);root=root or models_root()
    free=(hw.get('disk') or {}).get('free')
    ram=tier['ramBytes'];vram=tier['vramBytes']
    rows=[]
    for entry in CATALOG:
        if entry['kind']=='wake':continue  # ships with the app; repaired by the voice settings, never a choice here
        if entry['kind']=='engine' and not (tier['needsVulkanEngine'] or tier.get('needsCpuEngine')):continue
        path=installed_path(entry,root)
        fit=fit_for(entry,tier)
        fits=fit['level']!='too-large' if fit else (not ram or entry['ram']*GIB<=ram*1.05) and (not entry['vram'] or vram>=entry['vram']*GIB*.9)
        missing=[x for x in extra_entries(entry) if not extra_installed(x,root)]
        remaining=(0 if path else entry['bytes'])+sum(x['bytes'] for x in missing)
        rows.append({**{k:entry[k] for k in ('id','kind','name','file','bytes','sha256','blurb')},'source':urlsplit(entry['url']).hostname,
                     'installed':bool(path),'path':path,'fits':bool(fits),'fit':fit,'caps':list(entry.get('caps') or (entry['kind'],)),
                     'moe':bool(entry.get('active')),'extrasMissing':[x['role'] for x in missing],'downloadBytes':remaining,
                     'recommended':entry['id'] in {tier['chat'],tier['voiceChat'],tier['voice'],tier.get('imageModel')} or entry['kind']=='engine',
                     'enoughDisk':free is None or free>=remaining+512*1024**2})
    return {'hardware':hw,'tier':tier,'models':rows}


def _allowed_host(host):
    host=(host or '').lower().rstrip('.')
    return any(host==h or (h.startswith('.') and host.endswith(h)) for h in DOWNLOAD_HOSTS)


class RangeNotSatisfiable(RuntimeError):
    pass


class DownloadStatus(RuntimeError):
    def __init__(self,status):
        super().__init__(f'The download server answered {status}. Nothing was changed; try again later.');self.status=status


def _open_download(url,start,connect=None,expected_total=None,end=None,label='Model download'):
    from netwatch.ledger import purpose
    with purpose(label):return _open_download_inner(url,start,connect,expected_total,end)


def _open_download_inner(url,start,connect=None,expected_total=None,end=None):
    """HTTPS GET (of the bytes start..end when asked) following up to 6 redirects, each to an allowed host only. Returns (response, connection)."""
    import http.client,ssl
    from urllib.parse import urljoin
    for _ in range(7):
        parts=urlsplit(url)
        try:port=parts.port
        except ValueError:port=-1
        if parts.scheme!='https' or not _allowed_host(parts.hostname) or parts.username or parts.password or port not in (None,443):
            raise ValueError('The download was redirected to an unexpected address, so it was stopped.')
        conn=(connect or (lambda host:http.client.HTTPSConnection(host,timeout=30,context=ssl.create_default_context())))(parts.hostname)
        try:
            headers={'User-Agent':'OfflineStudio-ModelDownload','Accept-Encoding':'identity'}
            ranged=bool(start) or end is not None
            if ranged:headers['Range']=f"bytes={start}-{'' if end is None else end}"
            conn.request('GET',(parts.path or '/')+('?'+parts.query if parts.query else ''),headers=headers)
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):
                location=response.getheader('Location','');response.read();conn.close()
                url=urljoin(url,location);continue
            if response.status==416 and ranged:
                raise RangeNotSatisfiable('The server cannot continue the partial download.')
            if response.status not in (200,206):
                raise DownloadStatus(response.status)
            if response.status==206:
                # A 206 only answers a Range request. A present Content-Range must start where we resumed; a missing one is
                # tolerated because the SHA-256 pin still rejects a wrong file.
                header=response.getheader('Content-Range','') or ''
                match=re.fullmatch(r'\s*bytes\s+(\d+)-(\d+)/(\d+|\*)\s*',header)
                if not ranged or (header and (not match or int(match.group(1))!=start or int(match.group(2))<start or (
                        expected_total and match.group(3)!='*' and int(match.group(3))!=expected_total))):
                    raise RuntimeError('The server answered with an unexpected part of the file, so the download was stopped.')
            return response,conn
        except BaseException:
            try:conn.close()
            except Exception:pass
            raise
    raise RuntimeError('Too many redirects; the download was stopped.')


ENGINE_FILES=re.compile(r'^(?:llama-server\.exe|[A-Za-z0-9_.+-]+\.dll)$')


def _install_engine(entry,archive,folder):
    """Unpack only llama-server.exe and the top-level .dll files of the verified engine zip into its own folder."""
    import shutil,zipfile
    target=folder/entry['folder'];staging=folder/(entry['folder']+'.staging')
    def clear(path):
        if path.is_symlink() or path.is_file():path.unlink()
        elif path.exists():shutil.rmtree(path)
    clear(staging)  # a leftover from an interrupted install, possibly with subfolders
    staging.mkdir()
    try:
        with zipfile.ZipFile(archive) as bundle:
            for item in bundle.infolist():
                name=item.filename.replace('\\','/')
                if item.is_dir() or '/' in name.strip('/') or not ENGINE_FILES.match(name) or item.file_size>512*1024**2:continue
                with bundle.open(item) as source,open(staging/name,'wb') as out:shutil.copyfileobj(source,out,1024**2)
    except BaseException:
        shutil.rmtree(staging,ignore_errors=True);raise
    if not (staging/'llama-server.exe').is_file():
        shutil.rmtree(staging,ignore_errors=True);archive.unlink(missing_ok=True)
        raise RuntimeError('The graphics support package had no llama-server.exe; nothing was installed.')
    if target.exists() and not (target/'llama-server.exe').is_file():
        # An incomplete earlier folder is moved aside (never deleted) so the verified engine can be installed.
        stamp=int(time.time());aside=target.with_name(f"{target.name}.incomplete-{stamp}");n=1
        while aside.exists():aside=target.with_name(f"{target.name}.incomplete-{stamp}-{n}");n+=1
        target.rename(aside)
    if target.exists():raise ValueError(f'{target} already exists; it was left untouched.')
    os.replace(staging,target);archive.unlink(missing_ok=True)
    return str(target/'llama-server.exe')



def chosen_chat_engine(choice='auto',gpu_layers='auto',hw=None,*,multimodal=False,avx2=None):
    """The approved official llama-server to run instead of the bundled CUDA one, or None.
    Automatic: when this PC's usable graphics card is AMD or Intel (no NVIDIA), and always when the processor has no
    AVX2 (the bundled engine would crash there; the official one picks a CPU build that fits)."""
    choice=str(choice or 'auto').strip().lower()
    if not (cpu_has_avx2() if avx2 is None else avx2):
        server=vulkan_engine_path()
        return str(server) if server else None
    if multimodal:return None
    if choice in {'bundled','cuda'} or gpu_layers in (0,'0'):return None
    server=vulkan_engine_path()
    if not server:return None
    if choice=='vulkan':return str(server)
    hw=hw or detect_hardware(cuda_free_fn=lambda:None)
    return str(server) if hardware_tier(hw)['accelerator']=='vulkan' else None


_FLAG_CACHE={}


def server_flags(server):
    """Options this llama-server build accepts, read from its --help (cached per file)."""
    import subprocess
    key=str(server)
    try:stamp=(key,Path(key).stat().st_mtime_ns)
    except OSError:return set()
    if stamp not in _FLAG_CACHE:
        try:
            out=subprocess.run([key,'--help'],capture_output=True,text=True,errors='replace',timeout=30,
                               creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),cwd=str(Path(key).parent))
            flags=set(re.findall(r'(?<![\w-])(--?[A-Za-z][\w-]*)',(out.stdout or '')+(out.stderr or '')))
        except (OSError,subprocess.SubprocessError):return set()
        # Only a successful, non-empty answer is remembered; a cold timeout or failed run is retried next time.
        if (isinstance(out.returncode,int) and out.returncode!=0) or not flags:return flags
        _FLAG_CACHE[stamp]=flags
    return _FLAG_CACHE[stamp]


def adapt_server_command(command,flags):
    """Drop options another llama.cpp build does not know (with their value), renaming known equivalents."""
    if not flags:return list(command)
    renamed={'--no-ui':'--no-webui'}
    # Options the app passes with a value: their value is never read as an option (an API key can start with '-').
    valued={'-m','-c','-b','-ub','-np','-ngl','--fit','--fit-target','--load-mode','--flash-attn','-t','-tb','--cache-ram',
            '--mmproj','--reasoning-effort','--api-key','--host','--port','--device','--n-cpu-moe','-ncmoe',
            '-ctk','-ctv','--spec-type'}
    def option(a):return a.startswith('-') and not re.match(r'^-\d',a)
    out=[command[0]];i=1
    while i<len(command):
        arg=command[i];value=i+1<len(command) and (arg in valued or not option(command[i+1]))
        if not option(arg):out.append(arg);i+=1;continue
        name=arg if arg in flags else renamed.get(arg) if renamed.get(arg) in flags else None
        if name:out.append(name);out.extend(command[i+1:i+2] if value else [])
        i+=2 if value else 1
    return out


def _size(n):
    return f"{n/GIB:.1f} GB" if n>=GIB else f"{n/1024**2:.0f} MB"


_DEVICE_CACHE={}


def vulkan_device(server,hw=None):
    """The Vulkan device of this PC's main graphics card (e.g. 'Vulkan0'). Without it llama.cpp also splits
    layers onto built-in graphics: measured 2026-11-26 on the owner's RTX 4060 + Intel UHD, 4.3 tokens/s."""
    import difflib,subprocess
    key=str(server)
    if key not in _DEVICE_CACHE:
        try:
            out=subprocess.run([key,'--list-devices'],capture_output=True,text=True,errors='replace',timeout=60,
                               creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),cwd=str(Path(key).parent))
        except (OSError,subprocess.SubprocessError):return None
        # The name keeps "(R)"/"(TM)" and ends where the memory figures start: "Name (8188 MiB, 7000 MiB free)".
        found=re.findall(r'^\s*(Vulkan\d+):\s*(.+?)\s*(?:\(\s*\d[\d.,]*\s*[KMGT]?i?B\b.*)?$',(out.stdout or '')+(out.stderr or ''),re.M)
        # Only a successful, non-empty answer is remembered.
        if (isinstance(out.returncode,int) and out.returncode!=0) or not found:return None
        _DEVICE_CACHE[key]=found
    devices=_DEVICE_CACHE[key]
    if not devices:return None
    hw=hw or detect_hardware(cuda_free_fn=lambda:None)
    main=[g for g in hw.get('gpus') or [] if not g.get('integrated')]
    if not main:return None
    target=max(main,key=lambda g:g['vramBytes'])['name'].casefold()
    return max(devices,key=lambda d:difflib.SequenceMatcher(None,target,d[1].casefold()).ratio())[0]
