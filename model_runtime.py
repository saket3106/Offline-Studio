"""Model-neutral metadata, behavior and lifecycle facade for EngineManager.

No model loader, catalog downloader or compatibility authority lives here.
Declared GGUF metadata is not native evidence. Resource estimates are advisory,
and the existing independent GPT probe policy remains unchanged.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import threading
import os
from typing import Protocol, Any
import json
import re
from types import MappingProxyType
from collections.abc import Mapping

GIB=1024**3


def gguf_quantization_label(value):
    return {0:'F32',1:'F16',2:'Q4_0',3:'Q4_1',7:'Q8_0',14:'Q4_K_S',15:'Q4_K_M',16:'Q5_K_S',
            17:'Q5_K_M',18:'Q6_K',32:'BF16',38:'MXFP4'}.get(value,'Unknown GGUF type') if type(value) is int else 'Unknown'


def model_display_name(declared_name, file_type):
    name=''.join(c for c in str(declared_name) if c.isprintable())[:160]
    quantization=gguf_quantization_label(file_type)
    if re.search(r'\b(?:awq|gptq)\b',name,re.IGNORECASE) and not quantization.startswith('Unknown'):
        # Keep the raw header label separately. AWQ/GPTQ in a declared name is
        # not the quantization identity of this GGUF file.
        name=re.sub(r'\b(?:awq|gptq)\b','',name,flags=re.IGNORECASE)
        name=' '.join(name.split()).strip(' -_')+' · GGUF '+quantization
    return name


def message_visible_text(content,metrics=None):
    """Use the turn's recorded identity, never the newly selected model."""
    from integrated_runtime import visible_assistant_text
    try:metrics=json.loads(metrics) if isinstance(metrics,str) else metrics
    except (TypeError,ValueError):metrics={}
    identity=metrics.get('model_identity',{}) if isinstance(metrics,dict) else {}
    architecture=identity.get('architecture') if isinstance(identity,dict) else None
    return visible_assistant_text(content,architecture=architecture)


def engine_visible_text(engine,content):
    from integrated_runtime import visible_assistant_text
    behavior=getattr(getattr(engine,'runtime',None),'behavior',None)
    architecture=behavior.family.value if isinstance(behavior,ModelBehavior) else None
    return without_tool_calls(visible_assistant_text(content,architecture=architecture))


_TOOL_CALL_TEXT=re.compile(r'^[ \t]*<tool_call>\s*(?:<function=|\{).*?(?:</tool_call>|\Z)',re.S|re.M)


def without_tool_calls(text):
    """Drop tool calls a model wrote as plain text when no tool was offered; they are never an answer. Code blocks are kept."""
    if '<tool_call>' not in text:return text
    parts=re.split(r'(^```.*?(?:^```[ \t]*$|\Z))',text,flags=re.S|re.M)
    return ''.join(part if index%2 else _TOOL_CALL_TEXT.sub('',part) for index,part in enumerate(parts)).strip()


def starts_tool_call(text):
    """The streamed text so far is, or may become, a tool call written as text: nothing of it is shown yet."""
    head=text.lstrip()[:11]
    return bool(head) and ('<tool_call>'.startswith(head))


class Family(str,Enum):
    GPT_OSS='gpt-oss'
    QWEN3='qwen3'
    QWEN35='qwen35'
    LLAMA='llama'
    GEMMA='gemma'
    OTHER='other'


def positive(value):return value if type(value) is int and 0<value<=2**63-1 else None


# Chat context windows tried from the largest down, and the attention-cache memory one may use (owner 2026-12-02 lifted
# the fixed 4096: "proceed with the second step"). Measured from the model files' own layout: Qwen3.5-9B keeps
# attention memory on 8 of its 32 layers (the rest are recurrent), 32 KiB per token, so 16k costs 512 MiB; gpt-oss
# 24 KiB and Gemma 4 E4B 28 KiB (sliding-window layers hold a fixed window); dense Qwen3-4B 144 KiB, so it stays 4096.
CHAT_CONTEXT_STEPS=(16384,12288,8192,6144,4096)
CHAT_CONTEXT_KV_BUDGET=640*1024**2


def kv_bytes_per_token(metadata):
    """Attention-cache bytes (f16 keys and values) one more token of context costs, from GGUF metadata; None if unknown.
    Only layers with full attention grow with the context: hybrid models name the interval of full-attention layers,
    sliding-window models name the window (and Gemma the per-layer pattern, False = full attention)."""
    m=metadata if isinstance(metadata,dict) else {}
    arch=m.get('general.architecture')
    if not isinstance(arch,str) or not arch:return None
    get=lambda key:m.get(arch+'.'+key)
    layers=positive(get('block_count'));kv_heads=get('attention.head_count_kv')
    if isinstance(kv_heads,(list,tuple)):kv_heads=max((v for v in kv_heads if positive(v)),default=None)
    kv_heads=positive(kv_heads)
    key=positive(get('attention.key_length'));value=positive(get('attention.value_length'))
    embedding,heads=positive(get('embedding_length')),positive(get('attention.head_count'))
    if not key and embedding and heads and embedding%heads==0:key=embedding//heads
    value=value or key
    if not (layers and kv_heads and key):return None
    interval=positive(get('full_attention_interval'));pattern=get('attention.sliding_window_pattern')
    if interval:full=max(1,layers//interval)
    elif isinstance(pattern,(list,tuple)) and len(pattern)==layers and all(isinstance(v,bool) for v in pattern):full=max(1,sum(1 for v in pattern if not v))
    elif positive(get('attention.sliding_window')):full=max(1,(layers+1)//2)
    else:full=layers
    return full*kv_heads*(key+value)*2


def chat_context_for(metadata,requested,budget=CHAT_CONTEXT_KV_BUDGET):
    """The largest context step (at most `requested`) whose attention cache fits `budget`, within the model's trained
    length. Unknown layouts keep 4096, the window every model here was verified with."""
    try:requested=int(requested)
    except (TypeError,ValueError):requested=CHAT_CONTEXT_STEPS[0]
    requested=max(2048,min(CHAT_CONTEXT_STEPS[0],requested))
    floor=min(requested,4096)
    per=kv_bytes_per_token(metadata)
    if not per:return floor
    m=metadata;limit=positive(m.get(str(m.get('general.architecture'))+'.context_length'))
    for step in CHAT_CONTEXT_STEPS:
        if step<=requested and (not limit or step<=limit) and step*per<=budget:return step
    return floor


def vision_pair_conflict(model_metadata,projector_metadata):
    """Reject contradictory declared families; a match is NOT native proof."""
    architecture=str(model_metadata.get('general.architecture','')).lower()
    name=re.sub(r'[^a-z0-9]','',str(projector_metadata.get('general.name','')).lower())
    if architecture in {'qwen3vl','qwen3vlmoe'} and 'qwen35' in name:
        return 'The selected Qwen3-VL model is paired with a Qwen3.5 projector.'
    if architecture in {'qwen35','qwen35moe'} and 'qwen3vl' in name:
        return 'The selected Qwen3.5 model is paired with a Qwen3-VL projector.'
    return ''


def _freeze(value):
    if isinstance(value,dict):return MappingProxyType({k:_freeze(v) for k,v in value.items()})
    if isinstance(value,list):return tuple(_freeze(v) for v in value)
    return value


@dataclass(frozen=True)
class ModelInfo:
    architecture:str
    display_name:str
    file_bytes:int
    context_limit:int|None
    template_sha256:str|None
    header_sha256:str
    observation:tuple
    metadata:Mapping
    warnings:tuple
    stored_tensor_elements:int|None=None

    @property
    def family(self):
        if self.architecture=='gpt-oss':return Family.GPT_OSS
        if self.architecture in {'qwen3','qwen3moe'}:return Family.QWEN3
        if self.architecture in {'qwen35','qwen35moe'}:return Family.QWEN35
        if self.architecture=='llama':return Family.LLAMA
        if self.architecture in {'gemma','gemma2','gemma3','gemma3n','gemma4'}:return Family.GEMMA
        return Family.OTHER

    @classmethod
    def from_inspection(cls,result):
        m=dict(result['metadata']);arch=m.get('general.architecture','')
        arch=arch if isinstance(arch,str) else ''
        name=m.get('general.name')
        if not isinstance(name,str) or not name.strip():name=arch or 'Unidentified local model'
        # Some converters write the placeholder 'Source' (Gemma 4 E4B, 2026-11-28): name it by family and size.
        if name.strip().lower()=='source' and arch:name=' '.join(str(x) for x in (arch,m.get('general.size_label')) if x)
        name=model_display_name(name,m.get('general.file_type'))
        template=m.get('tokenizer.chat_template',{})
        return cls(arch,name,int(result['fileSizeBytes']),positive(m.get(arch+'.context_length')),
                   template.get('sha256') if isinstance(template,dict) else None,
                   result['headerMetadataSha256'],tuple(result['fileObservation']),_freeze(m),tuple(result.get('warnings',())),positive(result.get('storedTensorElements')))

    def capability_report(self):
        return {'family':self.family.value,'architecture':self.architecture,'name':self.display_name,
                'contextMetadata':self.context_limit,'fileBytes':self.file_bytes,
                'storedTensorElements':self.stored_tensor_elements,'declaredParameterCount':positive(self.metadata.get('general.parameter_count')),
                'declared':{'name':self.metadata.get('general.name'),'chatTemplate':bool(self.template_sha256),'tokenizer':self.metadata.get('tokenizer.ggml.model'),
                            'quantizationFileType':self.metadata.get('general.file_type'),'splitCount':self.metadata.get('split.count',1)},
                'backendSupported':'NOT_ESTABLISHED_FOR_THIS_EXACT_BINARY',
                'executionVerified':[],'nativeCompatible':False,'identityScope':'header-and-file-observation; tensor integrity not verified',
                'warnings':list(self.warnings)}


@dataclass(frozen=True)
class ModelBehavior:
    family:Family=Family.GPT_OSS  # Explicit backwards-compatible legacy adapter.
    model_alias:str='gpt-oss-20b-local'
    provenance:str='legacy_existing_configuration'
    thinking_branch_observed:bool=False
    # Gemma 4's template thinks unless enable_thinking is false (measured 2026-11-28: 157 hidden tokens, no answer).
    thinking_switch:bool=False
    @classmethod
    def from_model(cls,info):
        template=info.metadata.get('tokenizer.chat_template',{})
        return cls(info.family,info.display_name or info.architecture,'inspected_metadata_not_native_acceptance',
                   template.get('enableThinkingBranchObserved') is True if isinstance(template,Mapping) else False,
                   info.architecture=='gemma4')

    @property
    def harmony(self):return self.family is Family.GPT_OSS

    def template_kwargs(self,effort=None):
        # Use only an observed Qwen template branch. Low-effort Agent/finalization requests
        # must reserve their bounded output for an answer instead of hidden text.
        if self.family in {Family.QWEN3,Family.QWEN35} and self.thinking_branch_observed:
            # Standard/automatic requests have a finite answer budget, not a
            # supported Qwen thinking-token budget. Keep that budget visible;
            # explicit Deep/high remains the opt-in thinking mode.
            return {'enable_thinking':effort=='high'}
        # Other families with the same template branch (SmolLM3, Nemotron, MiniCPM...) think only when asked to as well.
        if self.thinking_switch or self.thinking_branch_observed and not self.harmony:return {'enable_thinking':effort=='high'}
        return {'reasoning_effort':effort if effort in {'low','medium','high'} else 'low'} if self.harmony else {}

    def generation_options(self,effort,output):
        if not self.harmony:
            kwargs=self.template_kwargs(effort)
            return {'chat_template_kwargs':kwargs} if kwargs else {}
        return {'chat_template_kwargs':self.template_kwargs(effort),
                'reasoning_budget_tokens':min(output//3,{'low':0,'medium':256,'high':512}.get(effort,128))}


# A3: hidden thinking is capped per effort level and the answer gets its own reserve. Measured on Qwen3-8B Q4_K_M
# (RTX 4060, ~38 tok/s): uncapped High thinking ran 2400-2700 tokens (62-68 s) and then had no room left for the
# answer in a 4k context. 1280 thinking tokens is ~34 s and still reaches a good plan for hard questions.
REASONING_CAPS={'off':0,'low':256,'medium':768,'high':1280}
ANSWER_RESERVE_MIN=2048


def reasoning_cap(effort,max_tokens):
    """Thinking tokens allowed before the answer is forced. None when the effort level does not think."""
    base=REASONING_CAPS.get(str(effort or '').lower())
    if not base:return None
    try:limit=int(max_tokens)
    except (TypeError,ValueError):limit=base+64
    cap=max(128,min(base,limit-64))
    # Never allow more thinking than the whole request can produce.
    return cap if cap<limit else max(1,limit//2)


def answer_reserve(max_tokens):
    """Answer tokens guaranteed after thinking stops: at least 2k, scaled up for long requests."""
    try:limit=int(max_tokens)
    except (TypeError,ValueError):limit=0
    return max(ANSWER_RESERVE_MIN,min(3072,limit))


def capped_answer_messages(messages,notes):
    """The same request plus the thinking so far as private notes, asking for the final answer only."""
    notes=' '.join(str(notes or '').split())
    if len(notes)>3200:notes=notes[:1200]+' … '+notes[-2000:]
    tail=('\n\n[Private working notes from your thinking so far; do not repeat or mention them]\n'+notes+
          '\n\nNow write the complete final answer for the user, in the format they asked for.')
    out=[dict(m) for m in messages]
    for m in reversed(out):
        if m.get('role')=='user' and isinstance(m.get('content'),str):
            m['content']=m['content']+tail
            return out
    out.append({'role':'user','content':tail.strip()})
    return out


class TemplateContentStream:
    """Filter explicit think spans, without interpreting Harmony role tokens.

    The server owns templates/EOS/special tokens and separates structured
    reasoning fields. Explicit think spans are additionally suppressed here.
    Literal <think> examples are conservatively suppressed too; not semantic
    reasoning classification. A truncated hidden span never becomes visible.
    """
    def __init__(self):self.pending='';self.depth=0;self.hidden=False
    def feed(self,text):
        pending=self.pending+text;out=[];offset=0
        while offset<len(pending):
            lower=pending[offset:offset+8].lower()
            if lower.startswith('<think>'):
                self.depth+=1;self.hidden=True;offset+=7;continue
            if lower.startswith('</think>'):
                self.depth=max(0,self.depth-1);offset+=8;continue
            if '<think>'.startswith(lower) or '</think>'.startswith(lower):break
            next_tag=pending.find('<',offset+1 if pending[offset]=='<' else offset)
            end=next_tag if next_tag>=0 else len(pending)
            if not self.depth:out.append(pending[offset:end])
            offset=end
        self.pending=pending[offset:]
        return ''.join(out)
    def finish(self):
        # Do not flush an ambiguous partial opening/closing control tag.
        self.pending='';return ''


def estimate_memory(info,context,*,available_ram,available_vram=0,total_ram=None,profile='balanced',custom_options=None):
    """Conservative advisory envelope, not allocator demand or load permission."""
    if profile not in {'eco','balanced','performance','custom'}:raise ValueError('Unknown hardware profile')
    # An unknown (None) RAM observation is allowed: the fit verdicts become None instead of an error.
    if not positive(context) or any(type(v) is not int or v<0 for v in (available_ram,available_vram) if v is not None) or available_vram is None:
        raise ValueError('Finite nonnegative byte observations and positive context required')
    arch=info.architecture;m=info.metadata
    target=min(context,info.context_limit or context,32768)
    if profile=='eco':
        target=min(target,2048)
    elif profile=='balanced':
        target=min(target,4096)
    elif profile=='performance':
        target=min(target,8192)
    elif profile=='custom' and isinstance(custom_options,dict) and 'context' in custom_options:
        # 'auto', junk and values <= 0 keep the automatic target instead of crashing or going non-positive.
        wanted=custom_options['context']
        if type(wanted) is int and wanted>0:target=min(wanted,info.context_limit or 32768,32768)

    layers=positive(m.get(arch+'.block_count'));embedding=positive(m.get(arch+'.embedding_length'))
    heads=positive(m.get(arch+'.attention.head_count'));kv_heads=positive(m.get(arch+'.attention.head_count_kv'))
    key=positive(m.get(arch+'.attention.key_length'));value=positive(m.get(arch+'.attention.value_length'))
    if not key and embedding and heads and embedding%heads==0:key=embedding//heads
    if not value:value=key
    # Recurrent/hybrid/MoE allocators need their own measured contract. Never
    # assume a dense KV formula represents GPT-OSS or Qwen3.5 memory demands.
    dense=arch in {'llama','qwen3','gemma','gemma2','gemma3'}
    kv=2*target*layers*kv_heads*(key+value) if dense and all((layers,kv_heads,key,value)) else None
    reserve=max(GIB,int((total_ram or 0)*.08))
    overhead=768*1024**2
    cpu=info.file_bytes+overhead+reserve+(kv or 0)

    # GPU offload capacity based on available VRAM
    vram_reserve = GIB
    usable_vram = max(0, available_vram - vram_reserve)
    gpu_layers_possible = 0
    gpu_vram_consumed = 0
    host_ram_reduction = 0
    if layers and info.file_bytes > 0:
        bytes_per_layer = info.file_bytes / (layers + 2)
        if profile == 'eco':
            vram_target = usable_vram * 0.5
            gpu_layers_possible = min(layers, int(vram_target / bytes_per_layer)) if bytes_per_layer > 0 else 0
        elif profile == 'balanced':
            vram_target = usable_vram * 0.8
            gpu_layers_possible = min(layers, int(vram_target / bytes_per_layer)) if bytes_per_layer > 0 else 0
        elif profile == 'performance':
            gpu_layers_possible = min(layers, int(usable_vram / bytes_per_layer)) if bytes_per_layer > 0 else 0
        elif profile == 'custom' and isinstance(custom_options, dict) and 'gpu_layers' in custom_options:
            custom_layers = custom_options['gpu_layers']
            if custom_layers in ('all', -1):gpu_layers_possible = layers
            else:
                try:gpu_layers_possible = min(layers, max(0, int(custom_layers)))
                except (TypeError, ValueError):gpu_layers_possible = 0
        else:
            gpu_layers_possible = min(layers, int(usable_vram / bytes_per_layer)) if bytes_per_layer > 0 else 0

        gpu_vram_consumed = int(gpu_layers_possible * bytes_per_layer)
        host_ram_reduction = gpu_vram_consumed

    hybrid_cpu = max(overhead + reserve, cpu - host_ram_reduction)
    hybrid_likely_fits = (hybrid_cpu <= available_ram) if kv is not None and available_ram is not None else None

    cpu_cores = os.cpu_count() or 4
    if profile == 'eco':
        threads = max(1, min(2, cpu_cores - 1))
        batch = 32
    elif profile == 'balanced':
        threads = max(1, min(4, cpu_cores - 1))
        batch = 64
    elif profile == 'performance':
        threads = max(1, min(8, cpu_cores - 1))
        batch = 128
    elif profile == 'custom' and isinstance(custom_options, dict):
        def whole(key, default):
            try:return max(1, int(custom_options.get(key, default)))
            except (TypeError, ValueError):return default
        threads = whole('threads', max(1, min(4, cpu_cores - 1)))
        batch = whole('batch', 64)
    else:
        threads = max(1, min(4, cpu_cores - 1))
        batch = 64

    return {'status':'ADVISORY_ONLY' if kv is not None else 'INCOMPLETE_ALLOCATION_MODEL','context':target,
            'weightFileBytes':info.file_bytes,'kvEstimateBytes':kv,'runtimeOverheadAllowanceBytes':overhead,'systemReserveBytes':reserve,
            'cpuEnvelopeBytes':cpu if kv is not None else None,'cpuLikelyFits':cpu<=available_ram if kv is not None and available_ram is not None else None,
            'vramHeadroomAfterReserveBytes':usable_vram,
            'gpu_layers_possible':gpu_layers_possible,
            'gpu_vram_consumed_bytes':gpu_vram_consumed,
            'host_ram_reduction_bytes':host_ram_reduction,
            'hybrid_cpu_envelope_bytes':hybrid_cpu if kv is not None else None,
            'hybrid_likely_fits':hybrid_likely_fits,
            'automaticLoadAuthorized':False,
            'limitations':['File bytes are not resident/committed allocation.','CUDA offload, tensor copies, graph buffers and recurrent states need measured backend evidence.'],
            'threads':threads,
            'batch':batch,'profile':profile}


class ManagedTextRuntime(Protocol):
    def describe(self)->dict:...
    def load(self,*,progress:Any,cancel_event:threading.Event|None=None)->str:...
    def generate(self,messages:list[dict],**options)->Any:...
    def count_tokens(self,messages:list[dict],*,cancel_event:threading.Event|None=None)->int:...
    def cancel(self,cancel_event:threading.Event)->None:...
    def unload(self)->None:...


class EngineTextRuntime:
    """Typed lifecycle facade; all loading/resource ownership stays in manager."""
    def __init__(self,manager):self.manager=manager
    def describe(self):return self.manager.chat_status()
    def load(self,*,progress=lambda _:None,cancel_event=None,model=None):return self.manager.ensure_chat(progress,model=model,cancel_event=cancel_event)
    def generate(self,messages,**options):return self.manager.chat_completion(messages,**options)
    def count_tokens(self,messages,*,cancel_event=None):
        runtime=self.manager.runtime
        if not runtime or not runtime.ready:raise RuntimeError('Load the selected local model before counting its template tokens.')
        return runtime._prompt_tokens(messages,cancel_event=cancel_event) if cancel_event is not None else runtime._prompt_tokens(messages)
    def cancel(self,cancel_event):cancel_event.set()
    def unload(self):
        with self.manager.resource_lock,self.manager.lock:
            if self.manager._active_inference_count:raise RuntimeError('Cancel and finish the active generation before unloading.')
            self.manager._unload_chat(reason='Explicit model-independent unload')
