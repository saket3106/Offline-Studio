"""Static code analysis, the bounded in-process evaluator and the locked-down compute worker (a child process)."""
from __future__ import annotations

import ast
import builtins
from contextlib import redirect_stdout
from dataclasses import dataclass
import heapq
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from typing import Optional


def transaction_guarantee_failures(prompt, answer):
    """Reject an unsupported SQLite automatic transaction-cleanup claim.

    Static claim checking only: no model-supplied SQL or Python is executed.
    It is not a general transaction verifier.
    """
    if not re.search(r'\bsqlite\b',prompt,re.I) or not re.search(r'\btransaction\b',prompt,re.I):return []
    positive=False
    for match in re.finditer(r'automatically\s+(?:be\s+)?(?:rolled?\s*back|rolls?\s*back)|(?:rolled?\s*back|rolls?\s*back)\s+automatically',answer,re.I):
        before=answer[max(0,match.start()-65):match.start()]
        if not re.search(r'\b(?:not|never|doesn.t|won.t|isn.t|cannot|can.t)\s+(?:(?:be|get|necessarily|implicitly)\s+|guaranteed to (?:be )?)*$',before,re.I):positive=True
    if not positive:return []
    code='\n'.join(re.findall(r'```[^\n]*\n(.*?)```',answer,re.S))
    code=re.sub(r'(?m)^\s*#.*$|--[^\n]*','',code)
    mechanism=bool(re.search(r'\bROLLBACK\s*(?:;|TO\b)|\.rollback\s*\(|\bwith\s+(?:conn\w*|connection\w*|db)\s*:',code,re.I) or re.search(r'\bON\s+CONFLICT\s+ROLLBACK\b|\btransaction context manager\b',answer,re.I))
    if not mechanism:
        return ['The automatic transaction-rollback guarantee lacks a concrete failure-control mechanism. Recheck statement versus transaction scope and show executable failure cleanup or a specified rollback policy. Comments and BEGIN/COMMIT alone do not implement cleanup. Do not claim an unshown guarantee.']
    return []


def engineering_review_focus(prompt):
    """Domain-specific review obligations, never an answer or success verdict.

    These checks guide the existing single bounded review. They do not execute
    generated code or certify a protocol by matching technical vocabulary.
    """
    text=str(prompt)
    focus=[]
    if re.search(r'\b(?:crash|recovery|durability|interruption|atomicity)\b',text,re.I):
        focus.append('Separate process interruption from power-loss durability. Enumerate externally observable states at each persistence boundary, including between filesystem publication and metadata commit. Validate content and operation ownership before recovery promotes an artifact; existence alone is not completeness. State platform-specific flush assumptions and admit unknown guarantees.')
    if re.search(r'\b(?:concurren\w*|duplicate\w*|idempoten\w*|exactly.once|retry|retries)\b',text,re.I):
        focus.append('Trace two competing workers and retry after an ambiguous outcome. Distinguish atomic ownership or uniqueness enforcement from check-then-act. State the scope of idempotency and external side effects; do not infer exactly-once execution from a unique filename or a database flag.')
    if re.search(r'\b(?:sqlite|database|transaction\w*)\b',text,re.I):
        focus.append('Identify which operations participate in the same transaction and which cannot. Trace statement failure, exception cleanup, commit failure and retry; distinguish a failed statement from rollback of the whole transaction. Never credit comments or a BEGIN/COMMIT pair with missing failure cleanup.')
    if re.search(r'\bsavepoint\b',text,re.I):
        focus.append('Trace the position of every savepoint relative to every required write. ROLLBACK TO preserves changes made before its mark. Test each proposed alternative against the same user-required invariant; isolating a failed statement is not evidence that the enclosing business operation remains consistent.')
    if re.search(r'\b(?:lease|stale|fenc\w*|ownership|two workers)\b',text,re.I):
        focus.append('Construct the interleaving where a worker pauses after its last ownership check, another owner publishes, then the first resumes. The publication itself must reject stale ownership atomically or use a coherent immutable-generation protocol; a preceding check or lease expiry alone does not fence a writer.')
    if re.search(r'\b(?:manifest|wal|backup)\b',text,re.I):
        focus.append('Bind readers and restore operations to one validated generation. Independent copies or replacements do not constitute one atomic snapshot. Consider readers that opened the old manifest before publication and do not overwrite artifacts they still reference.')
    return '\n'.join(focus)


def verify_transaction_trace(events, required_groups):
    """Verify all-or-none effect groups at each acknowledged commit boundary.

    Restricted symbolic contract, NOT a SQL/Python evaluator. A caller supplies
    one connection's ordered, successfully executed control operations and
    explicit write/commit outcomes. Effects are unique opaque IDs, not balances.
    No concurrency, triggers, external effects, compensation or durability proof.
    Unrecognized input, unfinished transactions and ambiguous commits are UNKNOWN.
    An empty failure list is never a certificate for an arbitrary program.
    """
    pending=[];committed=[];marks=[];active=False;explicit=False;violations=[]
    seen=set();states=[]
    def result(status, reason='', supported=True, possible=None):
        return {'status':status,'supported':supported,'reason':reason,
                'committedEffects':list(committed),'pendingEffects':list(pending),
                'violations':list(violations),'boundaries':list(states),
                'possibleCommittedEffects':possible or [],
                'retryRequiresReconciliation':status=='UNKNOWN'}
    def unknown(reason):return result('UNKNOWN',reason,False)
    def valid_id(value):return isinstance(value,str) and bool(re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',value))
    if not isinstance(events,list) or not 1<=len(events)<=128:return unknown('Trace must contain 1–128 explicit events.')
    if not isinstance(required_groups,list) or not 1<=len(required_groups)<=16:return unknown('Explicit required effect groups are missing or oversized.')
    groups=[]
    for group in required_groups:
        if not isinstance(group,list) or not 2<=len(group)<=32 or not all(valid_id(v) for v in group) or len(set(group))!=len(group):return unknown('Invalid all-or-none effect group.')
        groups.append(set(group))
    def publish(index):
        nonlocal pending,active,explicit,marks
        committed.extend(pending);pending=[];active=False;explicit=False;marks=[]
        state=set(committed)
        broken=[sorted(g) for g in groups if state & g and not g<=state]
        if broken:violations.append({'event':index,'incompleteGroups':broken})
        states.append({'event':index,'committedEffects':list(committed),'incompleteGroups':broken})
    for index,event in enumerate(events):
        if not isinstance(event,dict):return unknown('Each event must be an object.')
        op=event.get('op')
        keys={'begin':{'op'},'write':{'op','effect','outcome'},'savepoint':{'op','name'},
              'rollback_to':{'op','name'},'release':{'op','name','outcome'},
              'rollback':{'op'},'commit':{'op','outcome'}}
        if not isinstance(op,str) or op not in keys or set(event)-keys[op]:return unknown('Unsupported operation or extra semantics.')
        if op=='begin':
            if active:return unknown('Nested BEGIN is not a successful control operation.')
            active=True;explicit=True
        elif op=='savepoint':
            if not valid_id(event.get('name')):return unknown('Invalid savepoint name.')
            active=True;marks.append((event['name'].casefold(),list(pending)))
        elif not active:return unknown('Explicit transaction/savepoint required before this operation.')
        elif op=='write':
            effect=event.get('effect');outcome=event.get('outcome')
            if not valid_id(effect) or effect in seen:return unknown('Write effects must have unique IDs; retry/idempotency cannot be inferred.')
            seen.add(effect)
            if outcome=='applied':pending.append(effect)
            elif outcome=='statement_aborted':pass
            elif outcome=='transaction_rolled_back':pending=[];marks=[];active=False;explicit=False
            else:return unknown('Write failure scope is not known.')
        elif op in {'rollback_to','release'}:
            if not valid_id(event.get('name')):return unknown('Invalid savepoint name.')
            matches=[n for n,(name,_) in enumerate(marks) if name==event['name'].casefold()]
            if not matches:return unknown('Successful operation references no live savepoint.')
            mark=matches[-1]
            if op=='rollback_to':pending=list(marks[mark][1]);marks=marks[:mark+1]
            else:
                if mark==0 and not explicit:
                    if event.get('outcome')=='success':publish(index)
                    elif event.get('outcome')=='unknown':
                        return result('UNKNOWN','Outermost RELEASE has an unacknowledged commit outcome.',possible=[list(committed),committed+pending])
                    else:return unknown('Outermost RELEASE needs an explicit commit outcome.')
                else:
                    if 'outcome' in event:return unknown('Inner RELEASE has no commit outcome in this contract.')
                    marks=marks[:mark]
        elif op=='rollback':pending=[];marks=[];active=False;explicit=False
        elif op=='commit':
            outcome=event.get('outcome')
            if outcome=='success':publish(index)
            elif outcome=='busy':pass  # SQLite BUSY leaves the transaction active.
            elif outcome=='unknown':
                return result('UNKNOWN','Commit acknowledgement is ambiguous; reconcile durable operation identity before retrying.',possible=[list(committed),committed+pending])
            else:return unknown('Commit failure scope is unspecified.')
    if violations:return result('PROVEN_INCONSISTENT','An acknowledged commit exposed an incomplete required group.')
    if active:return result('UNKNOWN','Transaction still active; no final outcome established.')
    return result('PROVEN_CONSISTENT','All acknowledged commit boundaries satisfy the declared all-or-none groups.')


def savepoint_scope_failures(prompt, answer):
    """Recognize one narrow contradictory transfer-policy explanation.

    Numbered, explicit begin/write/savepoint/failed-write/rollback/commit steps
    are analyzed as a hypothetical failure path. Unrecognized prose is not
    certified. The invariant is scoped to a requested safe debit/credit pair;
    unrelated partial-work policies and counterexamples are not rejected.
    """
    prompt=str(prompt);answer=str(answer)
    if len(prompt)>24000 or len(answer)>60000:return []
    if not (re.search(r'\bsqlite\b',prompt,re.I) and re.search(r'\bdebit\w*\b',prompt,re.I) and re.search(r'\bcredit\w*\b',prompt,re.I) and re.search(r'\bsafe\b|all.or.nothing|\batomic\w*\b',prompt,re.I)):return []
    if re.search(r'\b(?:allow|permit|require)\w*\s+(?:a\s+)?partial\s+commit\b',prompt,re.I):return []
    prose=re.sub(r'```.*?```','',answer,flags=re.S).replace('**','').replace('`','')
    matches=list(re.finditer(r'(?m)^\s*(\d{1,2})[.)]\s+([^\n]+)',prose))
    groups=[]
    for match in matches:
        if not groups or int(match[1])!=int(groups[-1][-1][1])+1:groups.append([])
        groups[-1].append(match)
    for group in groups:
        if len(group)<5 or int(group[0][1])!=1:continue
        end=group[-1].end();next_start=min([m.start() for m in matches if m.start()>end] or [len(prose)])
        tail=prose[end:next_start].split('\n#',1)[0][:800]
        # A later heading introduces a new policy and cannot endorse this one.
        tail=re.split(r'\n\s*(?:Using|Safe.failure|Alternative|Counterexample)\b',tail,flags=re.I)[0]
        claims=re.split(r'(?<=[.!?])\s+|\n+',tail)
        positive=False
        for clause in claims:
            if re.match(r'\s*(?:unsafe|counterexample|incorrect|false)\s*(?:claim)?\s*:',clause,re.I):continue
            claim=re.search(r'\b(?:ledger|operation|transfer|result|balance|invariant|transaction)\b.{0,40}\b(?P<property>consistent|atomic|all.or.nothing)\b',clause,re.I)
            if not claim:continue
            prefix=clause[max(0,claim.start('property')-45):claim.start('property')]
            negated=re.search(r'\b(?:not|never|cannot|can.t|isn.t)\s+(?:(?:be|remain|remains|necessarily|still)\s+)*$',prefix,re.I)
            if not negated:positive=True
        if not positive:continue
        events=[];writes=[];failed_attempt=False;recognized=True
        for match in group:
            step=match[2].strip()
            if re.match(r'Begin\s+(?:the\s+)?transaction\b',step,re.I):events.append({'op':'begin'})
            elif re.match(r'(?:Debit|Credit|Insert|Update|Delete)\b',step,re.I):
                effect='step-'+match[1];writes.append(effect);events.append({'op':'write','effect':effect,'outcome':'applied'})
            elif re.match(r'Attempt\s+(?:the\s+)?(?:credit|insert|update|delete)\b',step,re.I):
                effect='step-'+match[1];writes.append(effect);failed_attempt=True;events.append({'op':'write','effect':effect,'outcome':'statement_aborted'})
            elif re.match(r'SAVEPOINT\s+\w+',step,re.I):events.append({'op':'savepoint','name':re.match(r'SAVEPOINT\s+(\w+)',step,re.I)[1]})
            elif failed_attempt and (m:=re.match(r'If\b[^,]{1,80}\bfails?\b,\s*ROLLBACK\s+TO\s+(?:SAVEPOINT\s+)?(\w+)',step,re.I)):
                events.append({'op':'rollback_to','name':m[1]})
            elif failed_attempt and re.match(r'If\b[^,]{1,80}\bfails?\b,\s*ROLLBACK\s+(?:the\s+)?(?:entire|whole)\s+transaction',step,re.I):events.append({'op':'rollback'})
            elif re.match(r'Commit\s+(?:the\s+)?outer\s+transaction\b',step,re.I):events.append({'op':'commit','outcome':'success'})
            else:recognized=False;break
        if recognized and failed_attempt and len(writes)==2:
            verdict=verify_transaction_trace(events,[writes])
            if verdict['status']=='PROVEN_INCONSISTENT':
                return ['The stated savepoint failure path commits only part of the requested safe debit/credit operation, yet calls it consistent. ROLLBACK TO retains writes before the savepoint. Put the mark before all coupled writes, roll back the whole transaction, or explicitly justify an allowed partial policy; do not call isolation of one failed statement proof of the business invariant.']
    return []


def ambiguous_commit_failures(prompt, answer):
    """Reject explicit certainty/replay claims after a lost COMMIT acknowledgement.

    Only an explicitly ambiguous outcome qualifies. Ordinary SQLite BUSY is
    distinct and is not automatically treated as ambiguous. No omission check.
    """
    if not re.search(r'\b(?:sqlite|transaction)\b',str(prompt),re.I):return []
    if not re.search(r'\bcommit\b.{0,65}\b(?:unknown|ambiguous|timeout|timed out|lost acknowledgement|acknowledgement.*lost)\b|\b(?:unknown|ambiguous)\b.{0,40}\bcommit\b',str(prompt),re.I):return []
    prose=re.sub(r'```.*?```','',str(answer),flags=re.S).replace('**','')
    for clause in re.split(r'\n+|(?<=[.!?])\s+',prose):
        if re.match(r'\s*(?:counterexample|incorrect|false)\s*(?:claim)?\s*:',clause,re.I):continue
        if re.match(r'\s*(?:if|only (?:if|after))\b.{0,100}\b(?:verified|confirmed|reconciled)\b.{0,100}\b(?:not committed|no commit|rollback|idempotent)\b',clause,re.I):continue
        claim=re.search(r'\bcommit\b.{0,45}\b(?P<certainty>definitely|certainly|always)\b.{0,30}\b(?:failed|rolled back)\b|\b(?P<safety>safe(?:ly)?)\b.{0,30}\b(?:replay|retry)\b.{0,35}\b(?:whole|entire)\b.{0,20}\btransaction\b',clause,re.I)
        if claim:
            anchor=claim.start('certainty') if claim.group('certainty') else claim.start('safety')
            prefix=clause[max(0,anchor-70):anchor]
            denial=re.search(r'\b(?:not|never|cannot|can.t)\s+(?:(?:assume|say|claim|infer|conclude|that|the|a|commit|is|was|be|necessarily)\s+)*$',prefix,re.I)
            if denial:continue
            return ['An unacknowledged COMMIT does not prove rollback or safe replay of the entire transaction. Distinguish known SQLite BUSY (transaction still active) from an unknown outcome; reconcile durable operation identity and specify idempotency before retrying.']
    return []


def python_default_timing_failures(prompt,answer):
    """Check a language invariant against parsed function defaults, never exec.

    Narrow explanation check, not general code correctness. Only recognized
    non-constant defaults and an explicit first-call evaluation claim qualify.
    """
    if len(str(prompt))>24000 or len(str(answer))>60000:return []
    signatures=re.findall(r'\b(?:async\s+)?def\s+\w+\([^\n]*\)\s*(?:->[^\n:]+)?\s*:',str(prompt))[:12]
    has_default=False
    for signature in signatures:
        try:tree=ast.parse(signature+'\n    pass')
        except (SyntaxError,ValueError,RecursionError):continue
        node=tree.body[0]
        defaults=list(node.args.defaults)+[d for d in node.args.kw_defaults if d is not None]
        if any(isinstance(d,(ast.Call,ast.List,ast.Dict,ast.Set)) for d in defaults):has_default=True;break
    if not has_default:return []
    prose=re.sub(r'```.*?```','',str(answer),flags=re.S)
    for clause in re.split(r'\n+|;|(?<=[.!?])\s+|,?\s+(?:but|however)\s+',prose,flags=re.I):
        if re.match(r'\s*(?:false|incorrect|counterexample|myth)\s*(?:claim)?\s*:',clause,re.I):continue
        if re.search(r'\b(?:corrected|replacement|with None|inside the (?:function )?body)\b',clause,re.I):continue
        subject=r'\b(?:default(?: (?:argument|parameter|value|object))?|(?:the )?(?:set|list|dict|dictionary))\b'
        action=r'(?P<action>\b(?:created|evaluated|initialized|constructed|allocated|built)\b)'
        timing=r'(?P<timing>\b(?:first (?:function )?call|first invocation|first called|called (?:for )?the first time)\b)'
        match=(re.search(subject+r'.{0,45}'+action+r'.{0,65}'+timing,clause,re.I) or
               re.search(r'\b(?:when|on)\b.{0,60}'+timing+r'.{0,50}'+subject+r'.{0,45}'+action,clause,re.I))
        before=clause[max(0,match.start('action')-40):match.start('action')] if match else ''
        before_timing=clause[max(0,match.start('timing')-40):match.start('timing')] if match else ''
        negated=bool(re.search(r'\b(?:not|never|isn.t|wasn.t)\s+(?:necessarily\s+|actually\s+)?$',before,re.I) or re.search(r'\bnot\s+(?:on |at |during |when |its |the )*$',before_timing,re.I))
        if match and not negated:
            return ['The explanation contradicts Python default-argument evaluation: the parsed default expression is evaluated when the function definition executes, not on its first call. Distinguish default creation, function invocation, and delayed generator-body execution; do not claim these were tested without runtime evidence.']
    return []


def python_function_facts(text):
    """Bounded static function scopes; never evaluate defaults or run code.

    Recognizes fenced snippets or one contiguous function listing embedded in
    prose. Incomplete/unrecognized snippets yield no facts, not a correctness
    verdict. Nested bodies cannot turn their enclosing function into a generator.
    """
    text=str(text)
    if len(text)>24000:return []
    fenced=re.findall(r'```(?:python|py)?\s*\n(.*?)```',text,re.S|re.I)[:8]
    if fenced:candidates=fenced
    else:
        start=re.search(r'\b(?:async\s+)?def\s+\w+\s*\(',text)
        candidates=[text[start.start():]] if start else []
    facts={}
    class OwnYield(ast.NodeVisitor):
        found=False
        def visit_Yield(self,node):self.found=True
        def visit_YieldFrom(self,node):self.found=True
        def visit_FunctionDef(self,node):
            # Definition-time expressions belong to the enclosing scope, but
            # a nested function body does not.
            for value in node.decorator_list+node.args.defaults+[d for d in node.args.kw_defaults if d is not None]:self.visit(value)
            annotations=[arg.annotation for arg in node.args.posonlyargs+node.args.args+node.args.kwonlyargs if arg.annotation is not None]
            annotations += [arg.annotation for arg in (node.args.vararg,node.args.kwarg) if arg is not None and arg.annotation is not None]
            if node.returns is not None:annotations.append(node.returns)
            for value in annotations:self.visit(value)
        visit_AsyncFunctionDef=visit_FunctionDef
        def visit_Lambda(self,node):
            for value in node.args.defaults+[d for d in node.args.kw_defaults if d is not None]:self.visit(value)
        def visit_ClassDef(self,node):
            for value in node.bases+node.decorator_list+[k.value for k in node.keywords]:self.visit(value)
        def visit_GeneratorExp(self,node):
            if node.generators:self.visit(node.generators[0].iter)
    for candidate in candidates:
        code=textwrap.dedent(candidate).strip()
        tree=None
        for _ in range(3):
            try:
                tree=ast.parse(code)
                if sum(1 for _ in ast.walk(tree))>6000:tree=None;break
                # Compilation validates context restrictions without executing
                # imports, decorators, default expressions or function bodies.
                compile(tree,'<static function inspection>','exec',dont_inherit=True)
                break
            except (SyntaxError,ValueError,RecursionError) as exc:
                line=getattr(exc,'lineno',None)
                if not line or line<=1:tree=None;break
                lines=code.splitlines()
                trailing=lines[line-1] if line<=len(lines) else ''
                # Only remove clearly separate trailing request prose, never
                # truncate a broken statement into an apparently valid program.
                if trailing[:1].isspace() or not re.match(r'(?:Explain|Discuss|Describe|What|How|Do not|Keep|Return|Please|Answer|Note|Also)\b',trailing):tree=None;break
                code='\n'.join(code.splitlines()[:line-1])
                tree=None
        if tree is None:continue
        primary={id(node) for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        for node in ast.walk(tree):
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
            visitor=OwnYield()
            for statement in node.body:visitor.visit(statement)
            kind=('async_generator' if isinstance(node,ast.AsyncFunctionDef) else 'generator') if visitor.found else ('coroutine' if isinstance(node,ast.AsyncFunctionDef) else 'ordinary')
            fact={'name':node.name,'kind':kind,'primary':id(node) in primary}
            key=(node.name,kind,ast.dump(node,include_attributes=False))
            if key in facts:fact['primary']=facts[key]['primary'] or fact['primary']
            facts[key]=fact
    return list(facts.values())


def python_generator_timing_failures(prompt,answer):
    """Reject explicit call/iteration contradictions for recognized generators.

    Checks narrow observable assertions, not unrestricted semantic entailment.
    Argument/default evaluation and calls which drive an iterator are distinct
    from invoking a generator function. Unknown/mixed function scopes fail open
    for this checker and are never certified as correct.
    """
    if len(str(answer))>60000:return []
    facts=python_function_facts(prompt)
    generators={f['name'] for f in facts if f['kind'] in {'generator','async_generator'}}
    ambiguous={f['name'] for f in facts if f['kind'] not in {'generator','async_generator'}} & generators
    generators-=ambiguous
    if not generators:return []
    primary=[f for f in facts if f['primary']]
    single_generator=len(primary)==1 and primary[0]['name'] in generators
    prose=re.sub(r'```.*?```','',str(answer),flags=re.S).replace('`','')
    # Split independent claims so an unrelated denial cannot exempt a false
    # execution claim later in the same answer.
    clauses=re.split(r'\n+|;|(?<=[.!?])\s+|,?\s+(?:but|however|and yet)\s+',prose,flags=re.I)
    timing=r'(?P<timing>\b(?:on|at|during)\s+(?:the\s+)?(?:first\s+)?(?:function\s+)?call\b|\bwhen\b.{0,60}\b(?:called|invoked)\b|\bcalling\b.{0,40})'
    action=r'(?P<action>\b(?:runs?|executes?|iterates?|starts?|yields?)\b)'
    for clause in clauses:
        if re.match(r'\s*(?:false|incorrect|counterexample|myth)\s*(?:claim)?\s*:',clause,re.I):continue
        call_names=re.findall(r'\b(?:calling\s+|call\s+to\s+)(\w+)\b|\b(\w+)\s*\(',clause,re.I)
        named={a or b for a,b in call_names}
        targets=set(re.findall(r'\b(?:calling\s+|call\s+to\s+)(\w+)\b',clause,re.I))-{'the','a','it','function','generator'}
        if targets-generators:continue
        ordinary={f['name'] for f in facts if f['kind']=='ordinary'}
        if named & ordinary and not named & generators:continue
        named_generator=any(re.search(r'\b'+re.escape(name)+r'\b',clause) for name in generators)
        explicit_generator=bool(re.search(r'\b(?:async(?:hronous)?\s+)?generator\b',clause,re.I))
        if not (explicit_generator or named_generator or single_generator and re.search(r'\b(?:function|body|loop)\b',clause,re.I)):continue
        match=(re.search(timing+r'.{0,100}'+action,clause,re.I) or re.search(action+r'.{0,100}'+timing,clause,re.I))
        if not match:continue
        # next/send/throw and asynchronous counterparts drive execution rather
        # than merely construct a generator object.
        call_window=clause[max(0,match.start('timing')-20):min(len(clause),match.end('timing')+60)]
        drivers=r'(?:next|anext|send|asend|throw|athrow|__next__|__anext__)'
        if re.search(r'\b(?:calling|call(?:\s+to)?|when)\s+(?:(?:the|its|their)\s+)?'+drivers+r'\b|\b'+drivers+r'\s+(?:method\s+)?(?:is\s+)?(?:called|invoked)\b',call_window,re.I):continue
        if re.search(r'\b(?:iteration|iterated|iterator advancement)\b',call_window,re.I):continue
        before_action=clause[max(0,match.start('action')-45):match.start('action')]
        before_timing=clause[max(0,match.start('timing')-35):match.start('timing')]
        if re.search(r'\b(?:not|never|doesn.t|won.t|cannot|can.t)\s+(?:immediately\s+|actually\s+|necessarily\s+)?$',before_action,re.I):continue
        if re.search(r'\bnot\s+(?:merely\s+|just\s+)?$',before_timing,re.I):continue
        after=clause[match.start('action'):]
        if re.match(r'starts?\s+without\s+(?:executing|running)\s+(?:its\s+|the\s+)?body\b',after,re.I):continue
        body=bool(re.search(r'\b(?:body|loop|iterates?|iteration|statements?|yields?)\b',after+' '+before_action[-30:],re.I))
        if not body:continue
        if re.match(r'yields?\s+(?:an?\s+)?(?:generator|iterator|awaitable|coroutine)\b',after,re.I):continue
        if re.search(r'\b(?:argument|default|decorator)\b',before_action[-30:],re.I) and not re.search(r'\b(?:body|loop)\b',before_action[-30:],re.I):continue
        return ['The explanation contradicts the parsed generator scope: calling its generator function constructs an iterator (an async iterator for an async generator), but does not execute its body or loop. Distinguish function invocation and argument/default evaluation from iteration or iterator advancement. Correct all contradictory sentences, even if another sentence already describes laziness correctly.']
    return []


def engineering_guarantee_failures(prompt, answer):
    """Narrow observable overclaim checks, not a general correctness oracle.

    Only positive guarantees tied to technical recovery requests are checked.
    Lack of a keyword is not proof of a defective design. Unrelated subtasks
    and ordinary explanations are not refused by this function.
    """
    failures=(python_default_timing_failures(prompt,answer)+python_generator_timing_failures(prompt,answer)
              +savepoint_scope_failures(prompt,answer)+ambiguous_commit_failures(prompt,answer))
    if not engineering_review_focus(prompt):return failures
    # Code literals and explicitly labelled counterexamples are not endorsed
    # prose guarantees. This checker does not certify generated implementations.
    prose=re.sub(r'```.*?```','',str(answer),flags=re.S)
    for clause in re.split(r'\n+|;|(?<=[.!?])\s+|,?\s+(?:but|however|and yet)\s+',prose,flags=re.I):
        if re.match(r'\s*(?:incorrect|false|unsafe|unsupported|counterexample|myth)\s*(?:claim)?\s*:',clause,re.I):continue
        guarantee=re.search(r'\b(?:guarantees?|ensures?|achieves?|provides?)\b',clause,re.I)
        prefix=clause[max(0,guarantee.start()-45):guarantee.start()] if guarantee else ''
        negated=bool(re.search(r'\b(?:not|cannot|can.t|never|no|doesn.t|fails? to)\s+(?:necessarily\s+|automatically\s+)?$',prefix,re.I))
        if negated:continue
        publication=bool(re.search(r'\bexactly.once\s+(?:publication|committed (?:result|effect|row)|database effect)\b',clause,re.I))
        scoped=publication and bool(re.search(r'\b(?:under|if|assuming|within)\b',clause,re.I)) and bool(re.search(r'\b(?:unique|idempotency key|atomic transaction|conditional update|compare.and.swap)\b',clause,re.I))
        if re.search(r'\b(?:guarantees?|ensures?|achieves?|provides?)\b.{0,60}\bexactly.once\b|\bexactly.once\s+(?:processing|execution)\s+is\s+guaranteed',clause,re.I) and not scoped:
            failures.append('An unqualified exactly-once guarantee is unsupported. State its scope, assumptions and atomic enforcement; distinguish one committed result from one execution or one external side effect.')
        if re.search(r'\b(?:rename|os\.replace|atomic replace)\b.{0,55}\b(?:guarantees?|ensures?)\b.{0,30}\b(?:durability|durable|power.loss)',clause,re.I):
            failures.append('Atomic namespace replacement alone does not establish power-loss durability. State the actual persistence boundaries and platform/filesystem assumptions or remove the guarantee.')
        if re.search(r'\b(?:file|artifact|output)\s+exist\w*\b.{0,35}\b(?:proves?|guarantees?|ensures?)\b.{0,35}\b(?:complete|valid|finished|safe)',clause,re.I):
            failures.append('Artifact existence alone does not prove a complete, valid result. Define content validation and operation identity checks before promotion or reuse.')
    return list(dict.fromkeys(failures))


@dataclass
class CodeExecutionResult:
    success: bool
    stdout: str = ""
    stderr: str = ""
    error_message: str = ""
    returncode: int = 0
    timed_out: bool = False


class _ReturnValue(Exception):
    def __init__(self, value): self.value = value


class _BoundedInterpreter:
    """Deterministic AST evaluator. No Python exec/eval, imports, attributes or I/O.

    This is a deliberately small language, not a general Python sandbox.
    Every node/iteration consumes a shared budget; values, call depth and output
    are bounded before expensive operations. Unsupported Python is rejected.
    """
    def __init__(self, timeout, max_chars):
        import time
        self.deadline = time.monotonic() + min(5., max(.01, timeout))
        self.budget = 20000; self.depth = 0; self.output = ''; self.max_chars = max_chars
        self.functions = {}; self.globals = {}

    def tick(self):
        import time
        self.budget -= 1
        if self.budget < 0 or time.monotonic() > self.deadline:
            raise TimeoutError('Bounded check exceeded its time or instruction budget')

    def bounded(self, value):
        stack=[(value,0)]; count=0
        while stack:
            item,depth=stack.pop();count+=1
            if count>8192 or depth>12: raise ValueError('Nested value limit exceeded')
            if isinstance(item,(list,tuple,set,dict)):
                if len(item)>4096: raise ValueError('Value size limit exceeded')
                stack.extend((x,depth+1) for x in (list(item.keys())+list(item.values()) if isinstance(item,dict) else item))
        if isinstance(value, int) and value.bit_length() > 4096:
            raise ValueError('Integer size limit exceeded')
        if isinstance(value, (str, list, tuple, dict, set, range)) and len(value) > 4096:
            raise ValueError('Value size limit exceeded')
        return value

    def cap_arguments(self, name, args):
        """Reject oversized work before a builtin allocates or spins in C (range(10**10), list(range(10**10)))."""
        if name=='range':
            if not 1<=len(args)<=3 or not all(type(a) is int for a in args): raise ValueError('range() needs 1-3 integer arguments')
            r=range(*args)
            try: size=len(r)
            except OverflowError: size=1<<62
            if size>4096: raise ValueError('Value size limit exceeded')
        for a in args:
            if isinstance(a,range):
                try: size=len(a)
                except OverflowError: size=1<<62
                if size>4096: raise ValueError('Value size limit exceeded')
            elif isinstance(a,(list,tuple,set,dict,str)) and len(a)>4096: raise ValueError('Value size limit exceeded')

    def expr(self, n, env):
        self.tick()
        if isinstance(n, ast.Constant): return self.bounded(n.value)
        if isinstance(n, ast.Name):
            if n.id in env: return env[n.id]
            if n.id in self.globals: return self.globals[n.id]
            raise NameError(n.id)
        if isinstance(n, (ast.List, ast.Tuple, ast.Set)):
            self.bounded(range(len(n.elts)))
            items = [self.expr(x, env) for x in n.elts]
            return items if isinstance(n, ast.List) else tuple(items) if isinstance(n, ast.Tuple) else set(items)
        if isinstance(n, ast.Dict): return self.bounded({self.expr(k,env):self.expr(v,env) for k,v in zip(n.keys,n.values)})
        if isinstance(n, ast.UnaryOp):
            v=self.expr(n.operand,env)
            if isinstance(n.op,ast.Not): return not v
            if isinstance(n.op,ast.USub): return self.bounded(-v)
            if isinstance(n.op,ast.UAdd): return self.bounded(+v)
        if isinstance(n, ast.BinOp):
            import operator
            a,b=self.expr(n.left,env),self.expr(n.right,env)
            if isinstance(n.op,ast.Mult):
                if isinstance(a,(str,list,tuple)) and isinstance(b,int) and len(a)*max(0,b)>4096: raise ValueError('Value size limit exceeded')
                if isinstance(b,(str,list,tuple)) and isinstance(a,int) and len(b)*max(0,a)>4096: raise ValueError('Value size limit exceeded')
            if isinstance(n.op,ast.Pow) and (not isinstance(b,(int,float)) or abs(b)>64 or abs(a)>1000000): raise ValueError('Power limit exceeded')
            ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod,ast.Pow:operator.pow}
            if type(n.op) not in ops: raise ValueError('Operator unavailable in bounded checks')
            if isinstance(a,str) and isinstance(n.op,ast.Mod): raise ValueError('String formatting unavailable in bounded checks')
            return self.bounded(ops[type(n.op)](a,b))
        if isinstance(n,ast.Compare):
            import operator
            a=self.expr(n.left,env)
            ops={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.In:lambda a,b:a in b,ast.NotIn:lambda a,b:a not in b}
            for op,right in zip(n.ops,n.comparators):
                b=self.expr(right,env)
                if type(op) not in ops or not ops[type(op)](a,b): return False
                a=b
            return True
        if isinstance(n,ast.BoolOp):
            value=self.expr(n.values[0],env)
            for item in n.values[1:]:
                if isinstance(n.op,ast.And) and not value: return value
                if isinstance(n.op,ast.Or) and value: return value
                value=self.expr(item,env)
            return value
        if isinstance(n,ast.IfExp): return self.expr(n.body if self.expr(n.test,env) else n.orelse,env)
        if isinstance(n,ast.Slice):
            return slice(*(self.expr(p,env) if p is not None else None for p in (n.lower,n.upper,n.step)))
        if isinstance(n,ast.Subscript): return self.bounded(self.expr(n.value,env)[self.expr(n.slice,env)])
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
            return self.call(n.func.id,[self.expr(a,env) for a in n.args])
        raise ValueError('Python construct unavailable in bounded checks: '+type(n).__name__)

    def call(self,name,args):
            if name=='print':
                text=' '.join(str(a) for a in args)+'\n'
                if len(self.output)+len(text)>self.max_chars: raise ValueError('Output limit exceeded')
                self.output+=text; return None
            if name in self.functions:
                fn=self.functions[name]
                if len(args)!=len(fn.args.args): raise ValueError('Argument count mismatch')
                self.depth+=1
                if self.depth>20: raise ValueError('Call depth limit exceeded')
                local=dict(zip([a.arg for a in fn.args.args],args))
                try: self.block(fn.body,local)
                except _ReturnValue as r: return r.value
                finally: self.depth-=1
                return None
            self.cap_arguments(name,args)
            allowed={'len':len,'range':range,'sum':sum,'min':min,'max':max,'abs':abs,'round':round,'int':int,'float':float,'str':str,'bool':bool,'sorted':sorted,'list':list,'tuple':tuple,'all':all,'any':any,'enumerate':lambda v:list(enumerate(v)),'zip':lambda *v:list(zip(*v))}
            if name not in allowed: raise ValueError('Call unavailable in bounded checks: '+name)
            return self.bounded(allowed[name](*args))

    def assign(self,n,value,env):
        if not isinstance(n,ast.Name): raise ValueError('Only local variable assignment is supported')
        env[n.id]=self.bounded(value)

    def block(self, nodes, env):
        for n in nodes:
            self.tick()
            if isinstance(n,ast.FunctionDef):
                if n.decorator_list or n.args.defaults or n.args.vararg or n.args.kwarg: raise ValueError('Advanced function constructs unavailable')
                self.functions[n.name]=n
            elif isinstance(n,ast.Assign):
                value=self.expr(n.value,env)
                for target in n.targets: self.assign(target,value,env)
            elif isinstance(n,ast.AugAssign):
                self.assign(n.target,self.expr(ast.BinOp(left=n.target,op=n.op,right=n.value),env),env)
            elif isinstance(n,ast.Expr): self.expr(n.value,env)
            elif isinstance(n,ast.Return): raise _ReturnValue(self.expr(n.value,env) if n.value else None)
            elif isinstance(n,ast.If): self.block(n.body if self.expr(n.test,env) else n.orelse,env)
            elif isinstance(n,ast.For):
                for value in self.expr(n.iter,env):
                    self.tick();self.assign(n.target,value,env);self.block(n.body,env)
                self.block(n.orelse,env)
            elif isinstance(n,ast.While):
                while self.expr(n.test,env): self.tick();self.block(n.body,env)
                self.block(n.orelse,env)
            elif isinstance(n,ast.Assert):
                if not self.expr(n.test,env): raise AssertionError('Bounded assertion failed')
            elif not isinstance(n,ast.Pass): raise ValueError('Python construct unavailable in bounded checks: '+type(n).__name__)


def safe_execute_in_process(code: str, max_chars: int = 4000, timeout_seconds: float = 3.) -> CodeExecutionResult:
    """Evaluate the restricted deterministic subset; never execute arbitrary Python."""
    evaluator=_BoundedInterpreter(timeout_seconds,max_chars)
    try:
        if len(code)>100000: raise ValueError('Code size limit exceeded')
        tree=ast.parse(code)
        if sum(1 for _ in ast.walk(tree))>5000: raise ValueError('AST size limit exceeded')
        evaluator.block(tree.body,evaluator.globals)
        return CodeExecutionResult(True,stdout=evaluator.output)
    except Exception as exc:
        return CodeExecutionResult(False,stdout=evaluator.output,error_message=str(exc),returncode=1,timed_out=isinstance(exc,TimeoutError))


def inspect_python(code: str, kind='executable') -> dict:
    """Static checks only. Warnings are advisory, not proof of program correctness."""
    if len(code)>100000:return {'valid':False,'executed':False,'error':'Code size limit exceeded','warnings':[]}
    if kind=='pseudocode': return {'valid':None,'executed':False,'kind':kind,'warnings':['Pseudocode: executable syntax checks skipped.']}
    valid,error=validate_python_syntax(code)
    if not valid: return {'valid':False,'executed':False,'error':error,'warnings':[]}
    tree=ast.parse(code); warnings=[]
    bound={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Store,ast.Param))}
    bound.update(n.arg for n in ast.walk(tree) if isinstance(n,ast.arg))
    bound.update(n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.ClassDef)))
    bound.update(a.asname or a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n,(ast.Import,ast.ImportFrom)) for a in n.names)
    import builtins
    for name in sorted({n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}-bound-set(dir(builtins))):
        warnings.append('Possibly undefined name or missing import: '+name)
    if any(isinstance(n,ast.Constant) and n.value is Ellipsis for n in ast.walk(tree)): warnings.append('Ellipsis placeholder: implementation may be illustrative or incomplete.')
    return {'valid':True,'executed':False,'kind':kind,'warnings':warnings,'limitation':'Static checks do not verify behavior, dependencies or platform compatibility.'}


def extract_code_blocks(text: str, language: Optional[str] = "python") -> list[str]:
    """Extract code blocks from markdown fences or raw code lines in text."""
    if not text:
        return []

    blocks: list[str] = []
    # Match markdown code fences: ``` or ~~~ (3 or more)
    # Allows leading whitespace, indentation, or list markers like '2. ```'
    fence_pattern = re.compile(
        r"^[ \t]*(?:[0-9]+[.)]\s*)?(`{3,}|~{3,})[ \t]*([a-zA-Z0-9_-]*)[ \t]*\r?\n(.*?)(?:\r?\n[ \t]*\1[ \t]*(?:\r?\n|\Z)|\Z)",
        re.MULTILINE | re.DOTALL,
    )

    for m in fence_pattern.finditer(text):
        lang = (m.group(2) or "").strip().lower()
        code = m.group(3)
        dedented = textwrap.dedent(code).strip()
        if not dedented:
            continue
        if language:
            target_lang = language.lower()
            allowed_langs = {target_lang}
            if target_lang == "python":
                allowed_langs.add("py")
            if lang in allowed_langs:
                blocks.append(dedented)
            elif not lang:
                # If untagged fence, check if it looks like python or parses
                if target_lang == "python":
                    try:
                        ast.parse(dedented)
                        blocks.append(dedented)
                    except SyntaxError:
                        if any(l.strip().startswith(("def ", "class ", "import ", "from ", "return ")) for l in dedented.splitlines()):
                            blocks.append(dedented)
                else:
                    blocks.append(dedented)
        else:
            blocks.append(dedented)

    if blocks:
        return blocks

    # Fallback: scan for contiguous python code (e.g. def/class/import statements) without English paragraphs. Fenced code
    # was judged above: a React component's `import {` was reported as a Python error (live test 2026-12-04).
    lines = fence_pattern.sub("\n", text).splitlines()
    code_lines: list[str] = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if not in_code:
            if stripped.startswith(("def ", "class ", "import ", "from ")):
                in_code = True
                code_lines.append(line)
        else:
            if not stripped or line.startswith((" ", "\t")) or stripped.startswith(("return ", "else:", "elif ", "except", "finally:")):
                code_lines.append(line)
            elif stripped.startswith(("def ", "class ", "import ", "from ", "#")):
                code_lines.append(line)
            else:
                break
    if code_lines:
        extracted = textwrap.dedent("\n".join(code_lines)).strip()
        if extracted:
            return [extracted]

    return []


def validate_python_syntax(code: str) -> tuple[bool, str]:
    """Check Python code syntax using AST parsing without executing it."""
    if not code or not code.strip():
        return True, ""
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as exc:
        line = exc.lineno or 1
        offset = exc.offset or 0
        msg = exc.msg or "Syntax error"
        return False, f"Python SyntaxError at line {line}, col {offset}: {msg}"
    except Exception as exc:
        return False, f"Python parse error: {exc}"


class SafeCodeRunner:
    """Opt-in bounded AST checker for a small pure Python subset.

    SECURITY NOTE:
    Execution is strictly disabled by default (enabled=False).
    When enabled, unsupported constructs are rejected. No Python subprocess,
    filesystem, network, imports, attributes or arbitrary bytecode execution.
    """

    def __init__(self, enabled: bool = False, timeout_seconds: float = 5.0, max_output_chars: int = 4000):
        self.enabled = enabled
        self.timeout_seconds = timeout_seconds
        self.max_output_chars = max_output_chars

    def run(self, code: str) -> CodeExecutionResult:
        if not self.enabled:
            # When disabled, only static syntax validation is performed
            is_valid, error = validate_python_syntax(code)
            if not is_valid:
                return CodeExecutionResult(
                    success=False,
                    error_message=f"Syntax check failed: {error}",
                    returncode=1,
                )
            return CodeExecutionResult(
                success=True,
                stdout="[Code execution disabled by security policy; syntax verified successfully]",
                returncode=0,
            )

        # First verify syntax before launching any execution
        is_valid, error = validate_python_syntax(code)
        if not is_valid:
            return CodeExecutionResult(
                success=False,
                error_message=f"Syntax validation failed before execution: {error}",
                returncode=1,
            )

        return safe_execute_in_process(code, self.max_output_chars, self.timeout_seconds)


# ---------------------------------------------------------------------------------------------------------------
# Calculation programs for the chat calculator (2026-11-29). Same model as _BoundedInterpreter: an AST walker, never
# exec/eval, no imports, no files, no network, no dunder or arbitrary attributes. It adds what multi-step maths needs:
# comprehensions, tuple unpacking, item assignment, f-strings, keyword arguments for helpers, safe methods on plain
# lists/dicts/strings/sets, and math/statistics/date/finance helpers, so a 9B model computes instead of guessing.
# ---------------------------------------------------------------------------------------------------------------
_CALC_METHODS = {
    list: {'append', 'extend', 'pop', 'insert', 'sort', 'reverse', 'count', 'index', 'copy', 'remove', 'clear'},
    dict: {'keys', 'values', 'items', 'get', 'pop', 'update', 'setdefault', 'copy'},
    str: {'upper', 'lower', 'strip', 'lstrip', 'rstrip', 'split', 'join', 'replace', 'startswith', 'endswith',
          'title', 'count', 'find', 'isdigit', 'zfill', 'center', 'ljust', 'rjust', 'splitlines'},
    set: {'add', 'discard', 'union', 'intersection', 'difference', 'issubset', 'issuperset', 'copy'},
    tuple: {'count', 'index'},
}


def _calc_date(value):
    import datetime
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    try:
        return datetime.date.fromisoformat(text[:10])
    except ValueError:
        raise ValueError('Dates must look like 2026-11-29 (year-month-day)') from None


def _calc_helpers():
    import calendar
    import datetime
    import decimal
    import fractions
    import math
    import statistics

    def factorial(n):
        if type(n) is not int or not 0 <= n <= 500:
            raise ValueError('factorial() takes a whole number from 0 to 500')
        return math.factorial(n)

    def comb(n, k):
        if not (type(n) is int and type(k) is int and 0 <= n <= 5000):
            raise ValueError('comb() takes whole numbers up to 5000')
        return math.comb(n, k)

    def perm(n, k=None):
        if not (type(n) is int and 0 <= n <= 5000 and (k is None or type(k) is int)):
            raise ValueError('perm() takes whole numbers up to 5000')
        return math.perm(n, k)

    def compound(principal, rate_percent, years, per_year=1, contribution=0):
        """Future value, compounding per_year times a year, with an optional deposit each period."""
        n = per_year * years
        r = rate_percent / 100 / per_year
        grown = principal * (1 + r) ** n
        if contribution:
            grown += contribution * (((1 + r) ** n - 1) / r if r else n)
        return grown

    def emi(principal, annual_rate_percent, months):
        """Monthly loan instalment on a reducing balance."""
        r = annual_rate_percent / 1200
        return principal / months if r == 0 else principal * r * (1 + r) ** months / ((1 + r) ** months - 1)

    def days_between(start, end):
        return (_calc_date(end) - _calc_date(start)).days

    def add_days(start, days):
        return (_calc_date(start) + datetime.timedelta(days=days)).isoformat()

    def add_months(start, months):
        d = _calc_date(start)
        year, month = divmod(d.year * 12 + d.month - 1 + months, 12)
        return datetime.date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1])).isoformat()

    def weekday(day):
        return _calc_date(day).strftime('%A')

    def today():
        return datetime.date.today().isoformat()

    def percent_change(old, new):
        return (new - old) / old * 100

    def percent_of(percent, value):
        return percent / 100 * value

    return {
        # math
        'sqrt': math.sqrt, 'isqrt': math.isqrt, 'exp': math.exp, 'log': math.log, 'log10': math.log10,
        'log2': math.log2, 'sin': math.sin, 'cos': math.cos, 'tan': math.tan, 'asin': math.asin, 'acos': math.acos,
        'atan': math.atan, 'atan2': math.atan2, 'hypot': math.hypot, 'radians': math.radians, 'degrees': math.degrees,
        'floor': math.floor, 'ceil': math.ceil, 'trunc': math.trunc, 'gcd': math.gcd, 'lcm': math.lcm,
        'fsum': math.fsum, 'prod': math.prod, 'isclose': math.isclose, 'factorial': factorial, 'comb': comb,
        'perm': perm, 'divmod': divmod,
        # statistics
        'mean': statistics.mean, 'fmean': statistics.fmean, 'median': statistics.median, 'mode': statistics.mode,
        'stdev': statistics.stdev, 'pstdev': statistics.pstdev, 'variance': statistics.variance,
        'pvariance': statistics.pvariance, 'harmonic_mean': statistics.harmonic_mean,
        'geometric_mean': statistics.geometric_mean, 'quantiles': statistics.quantiles,
        # exact numbers
        'Fraction': fractions.Fraction, 'Decimal': decimal.Decimal,
        # dates and money
        'days_between': days_between, 'add_days': add_days, 'add_months': add_months, 'weekday': weekday,
        'today': today, 'compound': compound, 'emi': emi, 'percent_change': percent_change, 'percent_of': percent_of,
        # builtins beyond the base profile
        'reversed': lambda v: list(reversed(v)), 'set': set, 'dict': dict,
        'format': lambda value, spec='': format(value, str(spec)), 'chr': chr, 'ord': ord, 'hex': hex, 'bin': bin,
    }


TABLE_HELP = (
    "count(where=None), total(column, where=None), average(column, where=None), median_of(column, where=None), "
    "minimum(column, where=None), maximum(column, where=None), distinct(column), count_by(column, where=None), "
    "sum_by(group_column, value_column, where=None), average_by(group_column, value_column, where=None), "
    "top(column, n=5, where=None), bottom(column, n=5, where=None), first_rows(n=5), column_values(column, where=None). "
    "where is a condition such as ('Region', '==', 'West') or a list of them (all must hold); operators: == != > >= < <= "
    "contains startswith. Grouped results are largest first."
)


def table_helpers(table: dict) -> dict:
    """Bounded, native helpers over one spreadsheet ({'columns', 'rows', 'numeric'} from document_tools.read_table).
    They do the per-row work in Python so whole sheets (up to 200k rows) answer exactly; every result is small."""
    import statistics
    rows = table.get('rows') or []
    columns = list(table.get('columns') or [])
    lookup = {name.casefold(): name for name in columns}
    ops = {'==': lambda a, b: a == b or str(a).casefold() == str(b).casefold(), '!=': lambda a, b: not (a == b or str(a).casefold() == str(b).casefold()),
           '>': lambda a, b: a is not None and a > b, '>=': lambda a, b: a is not None and a >= b,
           '<': lambda a, b: a is not None and a < b, '<=': lambda a, b: a is not None and a <= b,
           'contains': lambda a, b: str(b).casefold() in str(a or '').casefold(),
           'startswith': lambda a, b: str(a or '').casefold().startswith(str(b).casefold())}

    def col(name):
        found = lookup.get(str(name).casefold())
        if found is None:
            raise ValueError(f"No column named {name!r}. Columns: {', '.join(columns[:40])}")
        return found

    def matching(where):
        if not where:
            return rows
        conditions = [where] if isinstance(where, tuple) and len(where) == 3 and isinstance(where[1], str) else list(where)
        checks = []
        for condition in conditions:
            if not (isinstance(condition, (tuple, list)) and len(condition) == 3 and condition[1] in ops):
                raise ValueError("where needs (column, operator, value), e.g. ('Region', '==', 'West')")
            checks.append((col(condition[0]), ops[condition[1]], condition[2]))

        def keep(row):
            for name, op, value in checks:
                try:
                    if not op(row.get(name), value):
                        return False
                except TypeError:
                    return False
            return True
        return [row for row in rows if keep(row)]

    def numbers(column, where=None):
        name = col(column)
        values = [row[name] for row in matching(where) if isinstance(row.get(name), (int, float)) and not isinstance(row.get(name), bool)]
        return values

    def need(values, what):
        if not values:
            raise ValueError(f'{what}: no numeric values (the column may be text, or no row matched)')
        return values

    def ranked(pairs, n=None):
        ordered = sorted(pairs.items(), key=lambda item: (-item[1], str(item[0])))
        return dict(ordered[:min(int(n or 4096), 4096)])

    def group(group_column, value_column, where, reduce):
        g, v = col(group_column), col(value_column)
        buckets = {}
        for row in matching(where):
            value = row.get(v)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                buckets.setdefault(row.get(g), []).append(value)
        return ranked({key: reduce(values) for key, values in buckets.items()})

    def pick(column, n, where, reverse):
        name = col(column)
        candidates = [row for row in matching(where) if row.get(name) is not None and row.get(name) != '']
        try:
            ordered = sorted(candidates, key=lambda row: row[name], reverse=reverse)
        except TypeError:
            ordered = sorted(candidates, key=lambda row: str(row[name]), reverse=reverse)
        return [dict(row) for row in ordered[:max(0, min(int(n), 50))]]

    def round_mean(values):
        return statistics.fmean(values)

    return {
        'columns': columns, 'row_count': len(rows), 'numeric_columns': list(table.get('numeric') or []),
        'count': lambda where=None: len(matching(where)),
        'total': lambda column, where=None: math_fsum(numbers(column, where)),
        'average': lambda column, where=None: statistics.fmean(need(numbers(column, where), 'average')),
        'median_of': lambda column, where=None: statistics.median(need(numbers(column, where), 'median_of')),
        'minimum': lambda column, where=None: min(need(numbers(column, where), 'minimum')),
        'maximum': lambda column, where=None: max(need(numbers(column, where), 'maximum')),
        'distinct': lambda column: sorted({row.get(col(column)) for row in rows if row.get(col(column)) not in (None, '')}, key=str)[:4096],
        'count_by': lambda column, where=None: ranked(_tally(row.get(col(column)) for row in matching(where))),
        'sum_by': lambda group_column, value_column, where=None: group(group_column, value_column, where, math_fsum),
        'average_by': lambda group_column, value_column, where=None: group(group_column, value_column, where, round_mean),
        'top': lambda column, n=5, where=None: pick(column, n, where, True),
        'bottom': lambda column, n=5, where=None: pick(column, n, where, False),
        'first_rows': lambda n=5: [dict(row) for row in rows[:max(0, min(int(n), 50))]],
        'column_values': lambda column, where=None: [row.get(col(column)) for row in matching(where)][:4096],
    }


def math_fsum(values):
    import math
    return math.fsum(values)


def _tally(values):
    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def _calc_constants():
    import math
    return {'pi': math.pi, 'e': math.e, 'tau': math.tau, 'inf': float('inf')}


class _CalcInterpreter(_BoundedInterpreter):
    def __init__(self, timeout, max_chars):
        super().__init__(timeout, max_chars)
        self.budget = 200000
        self.helpers = _calc_helpers()
        self.globals.update(_calc_constants())

    def _iterate(self, generators, env, emit):
        def walk(index, scope):
            if index == len(generators):
                emit(scope)
                return
            gen = generators[index]
            if getattr(gen, 'is_async', 0):
                raise ValueError('async comprehensions are unavailable')
            for value in self.expr(gen.iter, scope):
                self.tick()
                inner = dict(scope)
                self.assign(gen.target, value, inner)
                if all(self.expr(cond, inner) for cond in gen.ifs):
                    walk(index + 1, inner)
        walk(0, env)

    def _print(self, args, sep=' ', end='\n'):
        text = str(sep).join(str(a) for a in args) + str(end)
        if len(self.output) + len(text) > self.max_chars:
            raise ValueError('Output limit exceeded')
        self.output += text

    def expr(self, n, env):
        if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            self.tick()
            out = []

            def keep(scope):
                out.append(self.expr(n.elt, scope))
                self.bounded(out)
            self._iterate(n.generators, dict(env), keep)
            return set(out) if isinstance(n, ast.SetComp) else out
        if isinstance(n, ast.DictComp):
            self.tick()
            out = {}

            def put(scope):
                out[self.expr(n.key, scope)] = self.expr(n.value, scope)
                self.bounded(out)
            self._iterate(n.generators, dict(env), put)
            return out
        if isinstance(n, ast.JoinedStr):
            self.tick()
            parts = []
            for value in n.values:
                if isinstance(value, ast.Constant):
                    parts.append(str(value.value))
                    continue
                item = self.expr(value.value, env)
                if value.conversion == ord('r'):
                    item = repr(item)
                elif value.conversion in (ord('s'), ord('a')):
                    item = str(item)
                spec = self.expr(value.format_spec, env) if value.format_spec is not None else ''
                parts.append(format(item, spec))
            return self.bounded(''.join(parts))
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            # Compound growth needs exponents above 64 (1.0075 ** 120); size is bounded by bit length instead.
            self.tick()
            a, b = self.expr(n.left, env), self.expr(n.right, env)
            import decimal
            import fractions
            numeric = (int, float, fractions.Fraction, decimal.Decimal)
            if not isinstance(a, numeric) or not isinstance(b, numeric) or isinstance(a, bool) or isinstance(b, bool):
                raise ValueError('Power needs two numbers')
            if not isinstance(a, float) and not isinstance(b, float):
                if abs(b) > 4096 or (b > 0 and abs(a) > 1 and b * max(1, int(abs(a)).bit_length()) > 4096):
                    raise ValueError('Power limit exceeded')
            try:
                return self.bounded(a ** b)
            except OverflowError:
                raise ValueError('Result is too large') from None
        if isinstance(n, ast.Call):
            self.tick()
            if any(isinstance(a, ast.Starred) for a in n.args):
                raise ValueError('*args calls are unavailable in calculations')
            args = [self.expr(a, env) for a in n.args]
            kwargs = {}
            for kw in n.keywords:
                if kw.arg is None or kw.arg.startswith('_'):
                    raise ValueError('**kwargs calls are unavailable in calculations')
                kwargs[kw.arg] = self.expr(kw.value, env)
            if isinstance(n.func, ast.Attribute):
                target = self.expr(n.func.value, env)
                if n.func.attr.startswith('_') or n.func.attr not in _CALC_METHODS.get(type(target), set()):
                    raise ValueError(f'.{n.func.attr}() is unavailable in calculations')
                if kwargs and not (n.func.attr == 'sort' and set(kwargs) == {'reverse'}):
                    raise ValueError('Only .sort(reverse=True) takes a keyword argument')
                self.cap_arguments(n.func.attr, args)
                return self.bounded(getattr(target, n.func.attr)(*args, **kwargs))
            if not isinstance(n.func, ast.Name):
                raise ValueError('Only named functions can be called in calculations')
            name = n.func.id
            if name in self.helpers and name not in self.functions:
                self.cap_arguments(name, args)
                try:
                    return self.bounded(self.helpers[name](*args, **kwargs))
                except OverflowError:
                    raise ValueError('Result is too large') from None
            if name == 'print':
                if set(kwargs) - {'sep', 'end'}:
                    raise ValueError('print() takes only sep= and end=')
                self._print(args, **kwargs)
                return None
            if name == 'sorted' and kwargs:
                if set(kwargs) != {'reverse'}:
                    raise ValueError('sorted() takes only reverse=True')
                self.cap_arguments(name, args)
                return self.bounded(sorted(*args, reverse=bool(kwargs['reverse'])))
            if kwargs:
                raise ValueError('Keyword arguments are unavailable for ' + name + '()')
            return self.call(name, args)  # user functions and the base builtins
        if isinstance(n, ast.Attribute):
            raise ValueError('Attribute access is unavailable in calculations')
        return super().expr(n, env)

    def assign(self, n, value, env):
        if isinstance(n, (ast.Tuple, ast.List)):
            items = list(value)
            if len(items) != len(n.elts):
                raise ValueError('Unpacking needs the same number of values and names')
            for target, item in zip(n.elts, items):
                self.assign(target, item, env)
            return
        if isinstance(n, ast.Subscript):
            container = self.expr(n.value, env)
            if not isinstance(container, (list, dict)):
                raise ValueError('Only list and dict items can be assigned')
            container[self.expr(n.slice, env)] = value
            self.bounded(container)
            return
        if isinstance(n, ast.Name) and n.id.startswith('__'):
            raise ValueError('That name is reserved in calculations: ' + n.id)
        super().assign(n, value, env)

    def block(self, nodes, env):
        for n in nodes:
            if isinstance(n, ast.AnnAssign) and n.value is not None:
                self.tick()
                self.assign(n.target, self.expr(n.value, env), env)
                continue
            super().block([n], env)


def run_calculation(code: str, timeout_seconds: float = 4.0, max_chars: int = 4000, table: dict | None = None) -> CodeExecutionResult:
    """Run a short calculation program. The value of a final bare expression is printed, notebook style.
    With `table` (an attached spreadsheet), the table helpers (TABLE_HELP) and its columns/row_count are available."""
    evaluator = _CalcInterpreter(timeout_seconds, max_chars)
    if table is not None:
        for name, value in table_helpers(table).items():
            (evaluator.helpers if callable(value) else evaluator.globals)[name] = value
    try:
        if len(code) > 20000:
            raise ValueError('Calculation is too long')
        tree = ast.parse(code)
        if sum(1 for _ in ast.walk(tree)) > 5000:
            raise ValueError('Calculation is too long')
        body = tree.body
        tail = body[-1] if body and isinstance(body[-1], ast.Expr) else None
        is_print = (tail is not None and isinstance(tail.value, ast.Call) and isinstance(tail.value.func, ast.Name)
                    and tail.value.func.id == 'print')
        if tail is not None and not is_print:
            evaluator.block(body[:-1], evaluator.globals)
            value = evaluator.expr(tail.value, evaluator.globals)
            if value is not None:
                evaluator._print([repr(value) if isinstance(value, str) else value])
        else:
            evaluator.block(body, evaluator.globals)
        return CodeExecutionResult(True, stdout=evaluator.output)
    except _ReturnValue:
        return CodeExecutionResult(False, stdout=evaluator.output, error_message='return outside a function', returncode=1)
    except Exception as exc:
        return CodeExecutionResult(False, stdout=evaluator.output, error_message=f'{type(exc).__name__}: {exc}',
                                   returncode=1, timed_out=isinstance(exc, TimeoutError))


_PROGRAM_HINT = re.compile(
    r'\n|;|^\s*[A-Za-z_]\w*\s*(?:,\s*[A-Za-z_]\w*\s*)*=(?!=)|\b(?:for|while|def|if)\b.*:|\bprint\s*\(|'
    r'\b(?:mean|fmean|median|mode|stdev|pstdev|variance|pvariance|compound|emi|days_between|add_days|add_months|'
    r'weekday|today|percent_change|percent_of|factorial|comb|perm|log|log10|log2|exp|sin|cos|tan|gcd|lcm|Fraction|'
    r'Decimal|quantiles|fsum|prod|floor|ceil|isqrt|hypot)\s*\(', re.M)


def looks_like_calculation_program(text: str) -> bool:
    """True when the calculator input is a program (several statements or a helper call), not one expression."""
    return bool(_PROGRAM_HINT.search(text or ''))


# ---------------------------------------------------------------------------------------------------------------
# Compute worker (2026-12-03): real Python for calculations and for checking code the model wrote, in a child process
# that has nothing to steal and nowhere to send it. Four independent layers; every one fails closed:
#   1. compute_policy: no double-underscore access, no introspection attributes, no string-driven attribute lookup.
#   2. The program sees only a short list of builtins and module copies that hold named pure functions.
#   3. An audit hook refuses files, network, processes, the registry, ctypes and new imports for the process lifetime.
#   4. Windows: low integrity token without privileges, a job with one process, memory/CPU/time limits and no UI access,
#      an empty environment. The child is created suspended and runs only after all of that is in place.
# ---------------------------------------------------------------------------------------------------------------
COMPUTE_FLAG = '--compute-worker'
COMPUTE_SECONDS = 6.0
COMPUTE_MEMORY = 256 * 1024 * 1024
_COMPUTE_FILE = '<program>'
_NAME_OK = {'__name__', '__debug__', '__slots__', '__doc__', '__hash__'}
_METHOD_OK = {f'__{name}__' for name in (
    'init new post_init call len bool repr str format hash eq ne lt le gt ge iter next reversed contains getitem setitem '
    'delitem missing add sub mul matmul truediv floordiv mod divmod pow lshift rshift and or xor neg pos abs invert round '
    'trunc floor ceil int float complex index radd rsub rmul rmatmul rtruediv rfloordiv rmod rdivmod rpow rlshift rrshift '
    'rand ror rxor iadd isub imul imatmul itruediv ifloordiv imod ipow ilshift irshift iand ior ixor enter exit length_hint').split()}
_ATTRIBUTE_OK = _METHOD_OK | {'__name__', '__qualname__', '__doc__', '__class__', '__mro__', '__setattr__'}
_DEFINE_OK = _METHOD_OK | {'__getattr__', '__setattr__', '__delattr__', '__get__', '__set__', '__delete__', '__set_name__',
                           '__init_subclass__', '__class_getitem__', '__del__', '__copy__', '__deepcopy__'}
_INTROSPECTION = re.compile(r'(?:gi|cr|ag|f|tb|co|func)_(?:frame|code|yieldfrom|await|origin|running|suspended|back|builtins|'
                            r'globals|locals|lasti|lineno|trace\w*|next|consts|names|closure|defaults|dict)$|_evaluate$')


def _is_dunder(name):
    return name.startswith('__') and name.endswith('__')


def _attribute_allowed(name):
    return not _INTROSPECTION.match(name) and (not _is_dunder(name) or name in _ATTRIBUTE_OK)


def compute_policy(tree):
    """Raise ValueError when the program uses something the compute worker never allows."""
    def no(node, what):
        raise ValueError(f'line {getattr(node, "lineno", "?")}: {what} is not available here')
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if not _attribute_allowed(node.attr):
                no(node, '.' + node.attr)
            if node.attr in ('__class__', '__mro__') and not isinstance(node.ctx, ast.Load):
                no(node, 'assigning ' + node.attr)
        elif isinstance(node, ast.Name):
            if _is_dunder(node.id) and node.id not in _NAME_OK:
                no(node, node.id)
        elif isinstance(node, (ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith)):
            no(node, 'async code')
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if _is_dunder(node.name) and node.name not in _DEFINE_OK:
                no(node, 'defining ' + node.name)
        elif isinstance(node, ast.MatchClass):
            # Positional class patterns read attributes named by a string (__match_args__).
            if node.patterns:
                no(node, 'a class pattern with positional parts (write Point(x=0) instead of Point(0))')
            for name in node.kwd_attrs:
                if not _attribute_allowed(name) or _is_dunder(name):
                    no(node, name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.asname for a in node.names] + [a.name for a in node.names if isinstance(node, ast.ImportFrom)]
            if any(name and _is_dunder(name) for name in names) or getattr(node, 'level', 0):
                no(node, 'that import')
        else:
            names = [getattr(node, field, None) for field in ('arg', 'name', 'rest')] + list(getattr(node, 'names', None) or [])
            if any(isinstance(name, str) and _is_dunder(name) for name in names):
                no(node, 'that name')


_COMPUTE_MODULES = {
    'math': None, 'cmath': None, 'bisect': None, 'heapq': None, 'fractions': ('Fraction',),
    'itertools': None, 'statistics': (
        'mean', 'fmean', 'median', 'median_low', 'median_high', 'median_grouped', 'mode', 'multimode', 'stdev', 'pstdev', 'variance',
        'pvariance', 'harmonic_mean', 'geometric_mean', 'quantiles', 'covariance', 'correlation', 'linear_regression', 'NormalDist', 'StatisticsError'),
    'decimal': ('Decimal', 'getcontext', 'setcontext', 'localcontext', 'Context', 'ROUND_HALF_UP', 'ROUND_HALF_EVEN', 'ROUND_HALF_DOWN', 'ROUND_UP',
                'ROUND_DOWN', 'ROUND_CEILING', 'ROUND_FLOOR', 'InvalidOperation', 'DivisionByZero', 'DecimalException', 'Inexact', 'Overflow'),
    'collections': ('Counter', 'defaultdict', 'deque', 'OrderedDict', 'namedtuple', 'ChainMap', 'UserDict', 'UserList', 'UserString'),
    'collections.abc': ('Iterable', 'Iterator', 'Mapping', 'MutableMapping', 'Sequence', 'MutableSequence', 'Set', 'MutableSet', 'Callable', 'Hashable',
                        'Sized', 'Container', 'Collection', 'Generator', 'Reversible', 'KeysView', 'ValuesView', 'ItemsView'),
    'functools': ('reduce', 'partial', 'lru_cache', 'cache', 'cmp_to_key', 'total_ordering', 'cached_property', 'partialmethod'),
    'operator': ('add', 'sub', 'mul', 'truediv', 'floordiv', 'mod', 'pow', 'neg', 'pos', 'abs', 'eq', 'ne', 'lt', 'le', 'gt', 'ge', 'and_', 'or_',
                 'xor', 'inv', 'invert', 'not_', 'truth', 'is_', 'is_not', 'contains', 'concat', 'countOf', 'indexOf', 'getitem', 'setitem',
                 'delitem', 'itemgetter', 'lshift', 'rshift', 'matmul', 'index', 'iadd', 'isub', 'imul'),
    're': ('compile', 'match', 'fullmatch', 'search', 'sub', 'subn', 'split', 'findall', 'finditer', 'escape', 'purge', 'error', 'Pattern', 'Match',
           'RegexFlag', 'I', 'IGNORECASE', 'M', 'MULTILINE', 'S', 'DOTALL', 'X', 'VERBOSE', 'A', 'ASCII', 'U', 'UNICODE'),
    'datetime': ('date', 'datetime', 'time', 'timedelta', 'timezone', 'tzinfo', 'UTC', 'MINYEAR', 'MAXYEAR'),
    'calendar': ('monthrange', 'isleap', 'leapdays', 'weekday', 'month_name', 'month_abbr', 'day_name', 'day_abbr', 'monthcalendar', 'timegm',
                 'MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY', 'SUNDAY'),
    'string': ('ascii_letters', 'ascii_lowercase', 'ascii_uppercase', 'digits', 'hexdigits', 'octdigits', 'punctuation', 'printable', 'whitespace', 'capwords'),
    'random': ('random', 'randint', 'randrange', 'choice', 'choices', 'sample', 'shuffle', 'uniform', 'gauss', 'normalvariate', 'seed', 'getrandbits',
               'triangular', 'betavariate', 'expovariate', 'Random'),
    'copy': ('copy', 'deepcopy'), 'json': ('dumps', 'loads', 'JSONDecodeError'),
    'enum': ('Enum', 'IntEnum', 'StrEnum', 'Flag', 'IntFlag', 'auto', 'unique'), 'abc': ('ABC', 'ABCMeta', 'abstractmethod'),
    'dataclasses': ('field', 'fields', 'asdict', 'astuple', 'replace', 'is_dataclass', 'FrozenInstanceError', 'InitVar', 'KW_ONLY'),
    'contextlib': ('contextmanager', 'suppress', 'nullcontext', 'closing'), 'io': ('StringIO', 'BytesIO'),
    'textwrap': ('dedent', 'indent', 'wrap', 'fill', 'shorten'), 'numbers': ('Number', 'Complex', 'Real', 'Rational', 'Integral'),
    'time': ('perf_counter', 'perf_counter_ns', 'monotonic', 'process_time', 'time', 'time_ns', 'strftime', 'localtime', 'gmtime', 'struct_time'),
    'array': ('array',), '__future__': ('annotations',), 'typing': (), 'sys': (),
    '_strptime': ('_strptime_datetime',),  # datetime.strptime asks the program's own import for it
}
_COMPUTE_BUILTINS = (
    'abs all any ascii bin bool bytearray bytes callable chr classmethod complex delattr dict dir divmod enumerate filter float format '
    'frozenset hash hex id int isinstance issubclass iter len list map max memoryview min next object oct ord pow print property range '
    'repr reversed round set slice sorted staticmethod str sum super tuple type zip NotImplemented Ellipsis __build_class__').split()
_AUDIT_OK = {'compile', 'exec', 'sys._getframe', 'sys._getframemodulename', 'builtins.id', 'sys.unraisablehook', 'time.sleep'}
_REAL_BUILTINS = frozenset(name for name in dir(builtins) if not name.startswith('_') and name not in ('copyright', 'credits', 'license', 'exit', 'quit'))
_AUDIT_SET_OK = {'__module__', '__qualname__', '__name__', '__doc__', '__bases__', '__defaults__'}  # namedtuple, NamedTuple and slots dataclasses


def _fixed(value):
    """A state as something that can be remembered: the local model often writes sets and lists."""
    if isinstance(value, (set, frozenset)):
        return frozenset(_fixed(item) for item in value)
    if isinstance(value, (list, tuple)):
        return tuple(_fixed(item) for item in value)
    return value


def cheapest(start, moves, done):
    """The cheapest way from start to a state for which done(state) holds: (total cost, states on the way), or None.
    moves(state) gives a (cost, next state) pair for every allowed move. The model describes the puzzle and this searches
    (2026-12-04: its own searches stopped at the first move, added both walkers' times or crashed)."""
    start = _fixed(start)
    best, before, queue, order = {start: 0}, {start: None}, [(0, 0, start)], 0
    while queue:
        cost, _, state = heapq.heappop(queue)
        if cost > best[state]:
            continue
        if done(state) if callable(done) else state == _fixed(done):
            way = []
            while state is not None:
                way.append(state)
                state = before[state]
            return cost, way[::-1]
        for step, following in moves(state) or ():
            if step < 0:
                raise ValueError('cheapest: a move has a negative cost')
            following, total = _fixed(following), cost + step
            if total < best.get(following, float('inf')):
                order += 1
                best[following], before[following] = total, state
                heapq.heappush(queue, (total, order, following))
        if len(best) > 300000:
            raise ValueError('cheapest: too many states; leave out of the state what does not matter')
    return None


def hint_holds(code, guess, right_place=0, wrong_place=0):
    """True when exactly so many digits of guess are right and in the right place, and right but in the wrong place. Named
    numbers: with a returned pair the model mixed up the order of the two (2026-12-04)."""
    code, guess = (str(v) if isinstance(v, (str, int)) else ''.join(map(str, v)) for v in (code, guess))
    right = sum(a == b for a, b in zip(code, guess))
    return (right, sum(min(code.count(d), guess.count(d)) for d in set(guess)) - right) == (right_place, wrong_place)


def _compute_environment(out, helpers):
    """The module the program runs in: named pure functions only, never the real modules or builtins."""
    import builtins
    import importlib
    import types
    import keyword

    def copy_of(name, names):
        real = importlib.import_module(name)
        module = types.ModuleType(name)
        for item in (names if names is not None else [n for n in dir(real) if not n.startswith('_')]):
            if hasattr(real, item) and not isinstance(getattr(real, item), types.ModuleType):
                setattr(module, item, getattr(real, item))
        return module

    modules = {name: copy_of(name, names) for name, names in _COMPUTE_MODULES.items()}
    import dataclasses
    import functools

    def safe_name(name):
        if type(name) is not str or not _attribute_allowed(name):
            raise AttributeError(f'{str(name)[:60]!r} is not available here')
        return name

    def safe_getattr(target, name, *default):
        return getattr(target, safe_name(name), *default)

    def safe_setattr(target, name, value):
        if _is_dunder(safe_name(name)):
            raise AttributeError(f'{name!r} cannot be set here')
        setattr(target, name, value)

    def safe_hasattr(target, name):
        return hasattr(target, safe_name(name))

    def safe_vars(target):
        if isinstance(target, (type, types.ModuleType, types.FunctionType)):
            raise TypeError('vars() works only on plain objects here')
        return dict(vars(target))

    def wraps(wrapped, *_):  # the real one copies attributes named by strings, __globals__ included
        def apply(wrapper):
            for name in ('__name__', '__qualname__', '__doc__'):
                if hasattr(wrapped, name):
                    setattr(wrapper, name, getattr(wrapped, name))
            return wrapper
        return apply

    def attrgetter(*names):
        for name in names:
            for part in (name.split('.') if type(name) is str else [name]):
                safe_name(part)

        def read(target, path):
            for part in path.split('.'):
                target = getattr(target, part)
            return target
        return lambda target: read(target, names[0]) if len(names) == 1 else tuple(read(target, name) for name in names)

    made = set()

    def dataclass(cls=None, /, **options):
        def build(target):
            # dataclasses writes source from field names; a class made with type() can carry any string there.
            for base in type.__dict__['__mro__'].__get__(target)[1:]:
                if '__dataclass_fields__' in base.__dict__ and base not in made:
                    raise TypeError('That base class is not available here')
            notes = target.__dict__.get('__annotations__', {})
            if type(notes) is not dict or any(type(name) is not str or not name.isidentifier() or keyword.iskeyword(name) or _is_dunder(name)
                                              for name in notes):
                raise TypeError('Field names must be plain identifiers')
            note = type.__dict__['__doc__'].__get__(target)
            if not note:
                target.__doc__ = ' '  # without one, dataclasses reads the code objects of the class to write it
            result = dataclasses.dataclass(target, **options)
            result.__doc__ = note
            made.add(result)
            return result
        return build if cls is None else build(cls)

    modules['functools'].wraps = wraps
    modules['functools'].update_wrapper = lambda wrapper, wrapped, *_: wraps(wrapped)(wrapper)
    modules['operator'].attrgetter = attrgetter
    modules['dataclasses'].dataclass = dataclass
    modules['time'].sleep = lambda seconds: None
    modules['collections'].abc = modules['collections.abc']

    class Hint:
        def __class_getitem__(cls, item):
            return cls
    typing = modules['typing']
    for name in ('Any Optional Union List Dict Set FrozenSet Tuple Deque DefaultDict Counter OrderedDict Type Callable Iterable Iterator Sequence Mapping '
                 'MutableMapping MutableSequence Generator Hashable Literal Final ClassVar Protocol Generic Self NoReturn Never Annotated Text Concatenate '
                 'Awaitable Coroutine AsyncIterator Collection Sized Container Reversible SupportsInt SupportsFloat TypeAlias TypeGuard').split():
        setattr(typing, name, type(name, (Hint,), {}))
    typing.TypedDict = type('TypedDict', (dict,), {})
    typing.TypeVar = typing.ParamSpec = lambda name, *_, **__: type('TypeVar', (Hint,), {})
    typing.NewType = lambda name, kind: kind
    typing.cast = lambda kind, value: value
    typing.overload = typing.final = typing.runtime_checkable = typing.override = lambda item: item
    typing.TYPE_CHECKING = False
    real_typing = importlib.import_module('typing')
    typing.NamedTuple = real_typing.NamedTuple
    system = modules['sys']
    system.maxsize, system.version_info, system.version, system.byteorder = sys.maxsize, sys.version_info, sys.version, sys.byteorder
    system.float_info, system.int_info, system.argv = sys.float_info, sys.int_info, ['program.py']
    system.getsizeof, system.intern, system.getrecursionlimit = sys.getsizeof, sys.intern, sys.getrecursionlimit
    limit, digits = sys.setrecursionlimit, sys.set_int_max_str_digits
    system.setrecursionlimit = lambda depth: limit(max(100, min(int(depth), 20000)))
    system.set_int_max_str_digits = lambda count: digits(max(640, min(int(count) or 50000, 50000)))
    system.stdout = system.stderr = out

    def load(name, globals=None, locals=None, fromlist=(), level=0):
        module = modules.get(name) if type(name) is str and not level else None
        if module is None:
            raise ModuleNotFoundError(f'{str(name)[:60]!r} is not available in this check (only pure standard-library modules are)', name=str(name))
        for item in fromlist or ():
            if item != '*' and not hasattr(module, item):
                raise ImportError(f'{item!r} of {name} is not available in this check')
        return module if fromlist else modules[name.split('.')[0]]

    def show(*values, sep=' ', end='\n', file=None, flush=False):
        print(*values, sep=sep, end=end, file=out if file is None else file)

    def no_input(prompt=''):
        raise RuntimeError('input() has no keyboard here; call the functions with example values instead')

    def leave(code=None):
        raise SystemExit(code)

    allowed = {name: getattr(builtins, name) for name in _COMPUTE_BUILTINS}
    allowed.update({name: value for name, value in vars(builtins).items() if isinstance(value, type) and issubclass(value, BaseException)})
    allowed.update({'True': True, 'False': False, 'None': None, '__debug__': True, '__import__': load, 'getattr': safe_getattr, 'setattr': safe_setattr,
                    'hasattr': safe_hasattr, 'vars': safe_vars, 'print': show, 'input': no_input, 'exit': leave, 'quit': leave})
    system.exit = leave
    program = types.ModuleType('__main__')
    if helpers:
        program.__dict__.update(_calc_helpers(), cheapest=cheapest, hint_holds=hint_holds)
        program.__dict__.update(_calc_constants())
        # "g0 * Isp * math.log(ratio)" without "import math" failed, and the model then worked the sum out by hand, wrongly (2026-12-04).
        program.__dict__.update({name: modules[name] for name in ('math', 'statistics', 'itertools', 'random', 'cmath') if name in modules})
        for name in ('set', 'dict', 'reversed', 'format', 'chr', 'ord', 'hex', 'bin', 'divmod'):
            program.__dict__.pop(name, None)  # the real builtins
    program.__dict__['__builtins__'] = allowed
    return program


class _AssertValues(ast.NodeTransformer):
    """assert a == b  ->  the failure names both values, so the reader can see what the code returned."""
    def visit_Assert(self, node):
        self.generic_visit(node)
        if node.msg is None and isinstance(node.test, ast.Compare) and len(node.test.ops) == 1:
            test = node.test
            left, right = ast.Name('__seen', ast.Store()), ast.Name('__want', ast.Store())
            test.left, test.comparators = ast.NamedExpr(left, test.left), [ast.NamedExpr(right, test.comparators[0])]
            node.msg = ast.Call(ast.Name('__assert_note', ast.Load()), [ast.Name('__seen', ast.Load()), ast.Name('__want', ast.Load())], [])
        return node

    def visit_ClassDef(self, node):
        return node  # names like __seen would be mangled inside a class body


class _Output:
    def __init__(self, limit):
        self.parts, self.size, self.limit = [], 0, limit

    def write(self, text):
        if type(text) is not str:
            text = str.__str__(text)
        room = self.limit - self.size
        if room <= 0 or len(text) > room:
            self.parts.append(text[:max(0, room)])
            self.size = self.limit
            raise RuntimeError(f'More than {self.limit} characters were printed; print only the result')
        self.parts.append(text)
        self.size += len(text)
        return len(text)

    def flush(self):
        pass


def _compute_program(request):
    """Run one program inside the worker. Returns the reply; never raises for anything the program does."""
    out = _Output(int(request.get('max_chars') or 4000))
    code = str(request.get('code') or '')
    reply = {'ok': False, 'out': '', 'error': '', 'unsupported': False}
    try:
        tree = ast.parse(code, _COMPUTE_FILE)
        compute_policy(tree)
    except SyntaxError as exc:
        reply['error'] = f'SyntaxError at line {exc.lineno}: {exc.msg}'
        return reply
    except ValueError as exc:
        reply.update(error=str(exc), unsupported=True)
        return reply
    program = _compute_environment(out, bool(request.get('helpers')))
    env = program.__dict__
    table = request.get('table')
    if table:
        env.update(table_helpers(table))
        env['rows'] = table['rows']
    env['__assert_note'] = lambda seen, want: f'left side was {repr(seen)[:300]}, right side was {repr(want)[:300]}'
    tail = None
    if request.get('echo') and tree.body and isinstance(tree.body[-1], ast.Expr):
        tail = ast.fix_missing_locations(ast.Expression(tree.body.pop().value))
    tree = ast.fix_missing_locations(_AssertValues().visit(tree))
    main = sys.modules['__main__']
    sys.modules['__main__'] = program
    sys.set_int_max_str_digits(50000)
    closed = [True]

    def deny(event, args):
        if closed[0] and event not in _AUDIT_OK and not (event == 'object.__setattr__' and args[1] in _AUDIT_SET_OK):
            raise PermissionError('Files, network, processes and system access are not available here')
    try:
        runnable = compile(tree, _COMPUTE_FILE, 'exec')
        last = compile(tail, _COMPUTE_FILE, 'eval') if tail is not None else None
        sys.addaudithook(deny)
        try:
            exec(runnable, env)
            if last is not None:
                value = eval(last, env)
                if value is not None:
                    out.write((value if type(value) is str else repr(value)) + '\n')
            reply['ok'] = True
        except SystemExit as exc:
            reply['ok'] = exc.code in (None, 0)
            reply['error'] = '' if reply['ok'] else 'The program ended with ' + repr(exc.code)[:200]
        except BaseException as exc:
            try:
                message = str.__str__(str(exc))[:600]  # the program's own __str__ may run here, with the hook closed
            except BaseException:
                message = ''
            line, trace = None, exc.__traceback__
            closed[0] = False  # reading a frame is itself an audited event; no program code runs in this loop
            while trace is not None:
                if trace.tb_frame.f_code.co_filename == _COMPUTE_FILE:
                    line = trace.tb_lineno
                trace = trace.tb_next
            closed[0] = True
            lines = code.split('\n')
            source = lines[line - 1].strip()[:200] if line and line <= len(lines) else ''
            reply['error'] = f'{type(exc).__name__}: {message}' + (f' (line {line}: {source})' if line else '')
            if isinstance(exc, RecursionError):
                reply['error'] += '. The function keeps calling itself: the stopping case is never reached or the argument does not get smaller; a loop that builds up from small cases avoids this'
            # open, input and the like exist in Python but not here: that is not an error of the program.
            missing = isinstance(exc, NameError) and getattr(exc, 'name', None) in _REAL_BUILTINS
            reply['unsupported'] = missing or isinstance(exc, (ModuleNotFoundError, ImportError, PermissionError)) or 'is not available here' in message \
                or 'input() has no keyboard' in message
    finally:  # the hook stays closed: finalizers of the program's objects may still run
        sys.modules['__main__'] = main
        reply['out'] = ''.join(out.parts)
    return reply


def compute_worker_main():
    """Entry point of the child process: one JSON request on stdin, one JSON reply on stdout."""
    import json
    if sys.stdin is None or sys.stdout is None:  # a windowed exe: use the inherited handles
        import ctypes
        import msvcrt
        kernel = ctypes.WinDLL('kernel32')
        kernel.GetStdHandle.restype = ctypes.c_void_p
        reader = os.fdopen(msvcrt.open_osfhandle(kernel.GetStdHandle(-10), os.O_RDONLY | os.O_BINARY), 'rb')
        writer = os.fdopen(msvcrt.open_osfhandle(kernel.GetStdHandle(-11), os.O_BINARY), 'wb')
    else:
        reader, writer = sys.stdin.buffer, sys.stdout.buffer
    request = json.loads(reader.read().decode('utf-8'))
    reply = _compute_program(request)
    writer.write(json.dumps(reply, ensure_ascii=True).encode('ascii'))
    writer.flush()
    os._exit(0)


def _lower_token(handle):
    """Take every privilege from the process and set its integrity level to low, so it cannot write to the user's files.
    Through ctypes: the installed app carries no win32security module."""
    import ctypes
    from ctypes import wintypes

    class SidAndAttributes(ctypes.Structure):
        _fields_ = [('Sid', ctypes.c_void_p), ('Attributes', wintypes.DWORD)]

    advapi, kernel = ctypes.WinDLL('advapi32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True)
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    advapi.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi.GetLengthSid.argtypes = [ctypes.c_void_p]; advapi.GetLengthSid.restype = wintypes.DWORD
    advapi.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]; kernel.LocalFree.argtypes = [ctypes.c_void_p]

    def must(done):
        if not done:
            raise ctypes.WinError(ctypes.get_last_error())

    token, low = wintypes.HANDLE(), ctypes.c_void_p()
    must(advapi.OpenProcessToken(handle, 0x80 | 0x08 | 0x20, ctypes.byref(token)))  # adjust default, query, adjust privileges
    try:
        must(advapi.AdjustTokenPrivileges(token, True, None, 0, None, None))
        must(advapi.ConvertStringSidToSidW('S-1-16-4096', ctypes.byref(low)))
        label = SidAndAttributes(low, 0x20)
        must(advapi.SetTokenInformation(token, 25, ctypes.byref(label), ctypes.sizeof(label) + advapi.GetLengthSid(low)))  # 25: integrity level
    finally:
        if low:
            kernel.LocalFree(low)
        kernel.CloseHandle(token)


def _restrict_process(process, seconds):
    """Put the suspended child into its job and lower its token before its first instruction. Returns the job."""
    import ctypes
    import win32job
    job = win32job.CreateJobObject(None, '')
    limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    limits['BasicLimitInformation']['LimitFlags'] = (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY |
        win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS | win32job.JOB_OBJECT_LIMIT_PROCESS_TIME | win32job.JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION)
    limits['BasicLimitInformation']['ActiveProcessLimit'] = 1
    limits['BasicLimitInformation']['PerProcessUserTimeLimit'] = int((seconds + 2) * 10_000_000)
    limits['ProcessMemoryLimit'] = limits['JobMemoryLimit'] = COMPUTE_MEMORY
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
    win32job.SetInformationJobObject(job, win32job.JobObjectBasicUIRestrictions, {'UIRestrictionsClass': 0xFF})
    win32job.AssignProcessToJobObject(job, int(process._handle))
    _lower_token(int(process._handle))
    resume = ctypes.WinDLL('ntdll').NtResumeProcess
    resume.argtypes = [ctypes.c_void_p]
    resume.restype = ctypes.c_long
    if resume(int(process._handle)) < 0:
        raise RuntimeError('The compute worker could not be started safely')
    return job


def run_python(code: str, seconds: float = COMPUTE_SECONDS, max_chars: int = 4000, helpers: bool = False, echo: bool = False,
               cancelled=None, table: dict | None = None) -> CodeExecutionResult:
    """Run a program in the compute worker. helpers adds the calculator's functions, echo prints a final bare expression.
    A result with returncode 2 means the program was not run (or not finished) because it needs something that is not
    available here; it says nothing about whether the program is right."""
    import json
    import threading
    import time
    if len(code) > 40000:
        return CodeExecutionResult(False, error_message='The program is too long to run here', returncode=2)
    try:
        compute_policy(ast.parse(code))
    except SyntaxError as exc:
        return CodeExecutionResult(False, error_message=f'SyntaxError at line {exc.lineno}: {exc.msg}', returncode=1)
    except (ValueError, RecursionError, MemoryError) as exc:
        return CodeExecutionResult(False, error_message=str(exc) or type(exc).__name__, returncode=2)
    if os.name != 'nt':
        return CodeExecutionResult(False, error_message='Running programs is available on Windows only', returncode=2)
    frozen = getattr(sys, 'frozen', False)
    # A virtual environment's python.exe starts a second process, which the job forbids.
    command = [sys.executable, COMPUTE_FLAG] if frozen else [getattr(sys, '_base_executable', sys.executable), '-I', '-S', '-B', str(Path(__file__).resolve()), COMPUTE_FLAG]
    environment = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
    environment.update({'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUTF8': '1'})
    request = json.dumps({'code': code, 'max_chars': max_chars, 'helpers': helpers, 'echo': echo, 'table': table and {key: table.get(key) for key in ('columns', 'rows', 'numeric')}}, default=str).encode('utf-8')
    process = job = None
    timed_out = False
    received = bytearray()
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=environment,
                                   cwd=tempfile.gettempdir(), creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004)
        job = _restrict_process(process, seconds)

        def read():
            try:
                while len(received) < 1024 * 1024:
                    chunk = process.stdout.read1(65536)
                    if not chunk:
                        return
                    received.extend(chunk)
            except (ValueError, OSError):
                pass
        reader = threading.Thread(target=read, daemon=True, name='compute-worker-output')
        reader.start()
        try:
            process.stdin.write(request)
            process.stdin.close()
        except OSError:
            pass
        deadline = time.monotonic() + seconds
        while process.poll() is None:
            if time.monotonic() >= deadline or (cancelled is not None and cancelled()):
                timed_out = True
                break
            reader.join(.02)
            if not reader.is_alive():
                process.wait(timeout=1)
        if not timed_out:
            reader.join(1)
    except Exception as exc:
        return CodeExecutionResult(False, error_message=f'The program could not be started: {type(exc).__name__}: {exc}', returncode=2)
    finally:
        if process is not None:
            process.kill()
            if job is not None:
                job.Close()
            process.wait(timeout=5)
            for pipe in (process.stdin, process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
    if timed_out:
        return CodeExecutionResult(False, error_message=f'The program was still running after {seconds:g} seconds and was stopped', returncode=1, timed_out=True)
    try:
        reply = json.loads(received.decode('ascii'))
    except ValueError:
        return CodeExecutionResult(False, error_message='The program used too much memory or time, or crashed, and was stopped', returncode=1)
    return CodeExecutionResult(bool(reply['ok']), stdout=str(reply['out']), error_message=str(reply['error']),
                               returncode=0 if reply['ok'] else 2 if reply['unsupported'] else 1)


CHECKS_NOTE = (
    "Do not write the solution. Write only checks for it: one Python code block with 8 assert statements, one per line, of the form "
    "assert f(input) == expected. First each example and each rule in the request, then the edge cases it mentions or implies. Keep the "
    "inputs so small that you are certain of every expected value, and take the expected value from the request. Where the request does "
    "not say what happens, write no check. The code defines: {names}")
SECOND_SOLUTION_NOTE = (
    "Work in two parts. Part 1, at most 180 words: list every rule in the request, say for each what the code must do, and trace by hand "
    "the one case that is easiest to get wrong. Part 2: the complete code in one Python code block. Use these names: {names}")
_PYTHON_BLOCK = re.compile(r"```[ \t]*(?:python3?|py)?[ \t]*\n(.*?)(?:```|\Z)", re.S | re.I)


_CLOSING = re.compile(r"#.*\b(?:after\s+['\"`]?yield|shut\s?down|clean(?:ing)?\s?up|tear\s?down|clos(?:e|es|ing)|releas(?:e|es|ing)|disconnect)", re.I)


def complete_context_managers(answer: str) -> str:
    """A context manager written without its `yield` cannot run; the line goes before the comment that starts the closing part.

    The local model left it out in 1 of 4 answers about opening and closing a resource in a web app (2026-12-04), with the comment
    "Code after 'yield' runs at shutdown" in place. Without such a comment nothing is changed."""
    def repaired(match):
        block = match.group(1)
        if 'contextmanager' not in block:
            return match.group(0)
        try:
            tree = ast.parse(block)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return match.group(0)
        lines, places = block.split('\n'), []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(ast.unparse(item).split('.')[-1] in ('contextmanager', 'asynccontextmanager') for item in node.decorator_list) \
                    and not any(isinstance(part, (ast.Yield, ast.YieldFrom)) for part in ast.walk(node)):
                indent = ' ' * node.body[0].col_offset
                place = next((at for at in range(node.body[0].end_lineno, node.end_lineno) if lines[at].startswith(indent + '#') and _CLOSING.search(lines[at])), None)
                if place is not None:
                    places.append((place, indent))
        for place, indent in sorted(places, reverse=True):
            lines.insert(place, indent + 'yield')
        start, end = match.start(1) - match.start(0), match.end(1) - match.start(0)
        return match.group(0)[:start] + '\n'.join(lines) + match.group(0)[end:]
    return _PYTHON_BLOCK.sub(repaired, answer or '')


def written_code(answer: str) -> tuple[str, str]:
    """The definitions in an answer's Python blocks and their signatures ('' when there are none that parse)."""
    blocks = []
    for block in _PYTHON_BLOCK.findall(answer or ''):
        try:
            if any(isinstance(node, (ast.FunctionDef, ast.ClassDef)) for node in ast.parse(block).body):
                blocks.append(block.rstrip())
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
    code = '\n\n'.join(blocks)
    names = []
    for node in ast.parse(code).body if code else []:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith('_'):
            names.append(f'{node.name}({ast.unparse(node.args)})')
        elif isinstance(node, ast.ClassDef):
            names.append(f'class {node.name}: ' + ', '.join(f'{part.name}({ast.unparse(part.args)})' for part in node.body if isinstance(part, ast.FunctionDef)))
    return code, '; '.join(names)[:800]


def written_checks(text: str) -> list[str]:
    """The conditions of the assert statements in a reply, without duplicates; a line that is not Python is skipped."""
    found = []
    for block in _PYTHON_BLOCK.findall(text or '') or [text or '']:
        try:
            body = ast.parse(block).body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            body = []
            for line in block.split('\n'):
                try:
                    body += ast.parse(line.strip()).body
                except (SyntaxError, ValueError, RecursionError, MemoryError):
                    continue
        found += [ast.unparse(node.test) for node in body if isinstance(node, ast.Assert)]
    return list(dict.fromkeys(item for item in found if len(item) < 600))[:12]


def run_checks(code: str, checks: list[str], cancelled=None) -> list[tuple[bool, str, str]] | None:
    """(passed, what was called, what came back) for every check; None when the code cannot be run here at all."""
    lines, calls = [], []
    for index, check in enumerate(checks):
        node = ast.parse(check, mode='eval').body
        # "f(x) == y": the value of f(x) tells more than True or False.
        split = isinstance(node, ast.Compare) and len(node.ops) == 1
        calls.append(ast.unparse(node.left) if split else check)
        test = ast.unparse(ast.Compare(ast.Name('seen_value', ast.Load()), node.ops, node.comparators)) if split else 'seen_value'
        lines += ['try:', f'    seen_value = ({calls[-1]})', f'    seen_text = repr(seen_value)[:200]',
                  f"    print('\\ncheck {index}:', int(bool({test})), seen_text)",
                  'except Exception as seen_error:', f"    print('\\ncheck {index}:', 0, 'raises ' + type(seen_error).__name__)"]
    run = run_python(code.rstrip() + '\n\n' + '\n'.join(lines), max_chars=40000, cancelled=cancelled)
    if run.returncode == 2:
        return None
    seen = {int(m[1]): (m[2] == '1', m[3].strip()) for m in re.finditer(r'^check (\d+): ([01]) (.*)$', run.stdout, re.M)} if run.success else {}
    missing = 'does not finish' if run.timed_out else (run.error_message or 'fails').split('. ')[0][:160]
    return [(*(seen.get(index, (False, missing)))[:1], calls[index], seen.get(index, (False, missing))[1]) for index in range(len(checks))]


def check_written_code(answer: str, ask, cancelled=None, quiet: bool = False, incomplete: bool = False, progress=None) -> tuple[str, dict]:
    """Run the code of a finished answer on checks written from the request alone, and correct it when a second, separately
    written solution does better on them. ask(note, max_tokens, temperature) puts one more question about the same request to the model.

    A failed check alone proves nothing: in 8 of 15 problems the local model got at least one expected value wrong
    (2026-12-03). So the answer is replaced only when the second solution passes checks the first one fails, and never
    when both give the same result. Returns the answer to show and what happened; quiet adds no sentence to the answer."""
    outcome = {'checks': 0, 'passed': 0, 'corrected': False}
    code, names = written_code(answer)
    broken = '' if names else '; '.join(re.findall(r'^(?:def|class) (\w+.*?):?[ \t]*$', '\n'.join(_PYTHON_BLOCK.findall(answer)), re.M))[:800]
    if not names and not broken:
        return answer, outcome
    checks = written_checks(ask(CHECKS_NOTE.format(names=names or broken), 800, 0.2))
    if not checks:
        return answer, outcome
    first = run_checks(code, checks, cancelled) if names else [(False, check, 'cannot run: the code has a syntax error') for check in checks]
    if first is None:
        return answer, outcome
    outcome.update(checks=len(checks), passed=sum(row[0] for row in first), first=''.join(str(int(row[0])) for row in first))
    if incomplete or not all(row[0] for row in first):
        if progress:
            progress('A check failed. Writing a second version…')
        # One separately written version; another one, with more freedom, only while nothing passes half of the checks.
        other, second = '', None
        for freedom in (0.2, 0.7):
            candidate, candidate_names = written_code(ask(SECOND_SOLUTION_NOTE.format(names=names or broken), 1800, freedom))
            rows = run_checks(candidate, checks, cancelled) if candidate_names else None
            if rows and (second is None or sum(row[0] for row in rows) > sum(row[0] for row in second)):
                other, second = candidate, rows
            reached = sum(row[0] for row in second or ())
            # Two or more checks fail and the second version, from the same thought, does no better: one freer attempt.
            if 2 * max(outcome['passed'], reached) >= len(checks) and (reached > outcome['passed'] or len(checks) - outcome['passed'] < 2):
                break
        if second:
            outcome['second'] = ''.join(str(int(row[0])) for row in second)
            better = [i for i, row in enumerate(second) if row[0] and not first[i][0]]
            worse = [i for i, row in enumerate(first) if row[0] and not second[i][0]]
            if len(better) > len(worse):
                outcome.update(corrected=True, passed=sum(row[0] for row in second), first_passed=outcome['passed'])
                block = f'```python\n{other}\n```'
                if quiet:
                    return block, outcome
                _, call, seen = first[better[0]]
                reason = 'The first version was cut off' if incomplete else f'The first version failed a check: `{call}` {seen if seen.startswith(("raises", "does not", "cannot")) else "returned `" + seen + "`"}'
                return f'{reason}. This one was written again from the request:\n\n{block}\n\n{_check_sentence(second)}'.rstrip(), outcome
    sentence = '' if quiet or incomplete else _check_sentence(first)
    return f'{answer.rstrip()}\n\n{sentence}'.rstrip() if sentence else answer, outcome


_RESULT_COMMENT = re.compile(r"^(\s*)(#\s*(?:(?:output|prints?|returns?|result|expected(?: output)?|gives)\s*:?\s*|(?:→|->|=>)\s*)?)(\S.*?)\s*$", re.I)


def correct_result_comments(answer: str, cancelled=None) -> str:
    """"print(f(3))  # 9": the result named beside a call is compared with what the code prints, and corrected.

    Only plain values are touched, only when the whole block runs here without an error and prints the same twice."""
    import io
    import tokenize
    for block in _PYTHON_BLOCK.findall(answer or ''):
        try:
            tree, lines = ast.parse(block), block.split('\n')
            comments = {token.start[0]: token for token in tokenize.generate_tokens(io.StringIO(block).readline) if token.type == tokenize.COMMENT}
        except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError):
            continue
        places, wanted = {}, []
        for index, node in enumerate(tree.body):
            call = node.value if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) else None
            comment = comments.get(node.end_lineno)
            if not call or not comment or not (isinstance(call.func, ast.Name) and call.func.id == 'print' and call.args and not call.keywords):
                continue
            match = _RESULT_COMMENT.match(comment.string)
            said = match[3] if match else ''
            try:
                value = ast.literal_eval(said)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                if not re.fullmatch(r"#\s*", match[2] if match else '#') and len(said.split()) <= 6:
                    value = said
                else:
                    continue
            places[index] = len(wanted)
            wanted.append((node.end_lineno, comment, match[2], said, value))
        if not wanted:
            continue
        for index, number in places.items():
            call = tree.body[index].value
            shown = ast.JoinedStr([ast.Constant(f'\nresult {number}: ')] + [ast.FormattedValue(ast.Call(ast.Name('repr', ast.Load()), [ast.Call(ast.Attribute(ast.Constant(' '), 'join', ast.Load()), [ast.Call(ast.Name('map', ast.Load()), [ast.Name('str', ast.Load()), ast.List(call.args, ast.Load())], [])], [])], []), -1)])
            tree.body[index] = ast.Expr(ast.Call(ast.Name('print', ast.Load()), [shown], []))
        try:
            code = ast.unparse(ast.fix_missing_locations(tree))
        except (ValueError, RecursionError, TypeError):
            continue
        runs = []
        for _ in range(2):
            run = run_python(code, max_chars=20000, cancelled=cancelled)
            if not run.success:
                break
            runs.append({int(m[1]): ast.literal_eval(m[2]) for m in re.finditer(r"^result (\d+): ('.*'|\".*\")$", run.stdout, re.M)})
            if all(str(value) == runs[0].get(number) or said == runs[0].get(number) for number, (_, _, _, said, value) in enumerate(wanted)):
                break
        if not runs or any(run != runs[0] for run in runs):
            continue
        for number, (line, comment, lead, said, value) in enumerate(wanted):
            real = runs[0].get(number)
            if real is None or len(real) > 80 or '\n' in real or real in (str(value), said) or _same_value(real, value):
                continue
            shown = repr(real) if isinstance(value, str) and value != said else real
            lines[line - 1] = lines[line - 1][:comment.start[1]] + lead + shown
        fixed = '\n'.join(lines)
        if fixed != block:
            answer = answer.replace(block, fixed, 1)
    return answer


def _same_value(real: str, value) -> bool:
    """1.0 and 1, {2, 1} and {1, 2}, 0.33 for 0.3333: not worth a correction."""
    try:
        other = ast.literal_eval(real)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return ' '.join(real.split()).casefold().strip('"\'') == ' '.join(str(value).split()).casefold().strip('"\'.')
    if other == value:
        return True
    if isinstance(other, (int, float)) and isinstance(value, (int, float)) and not isinstance(value, bool):
        digits = len(str(value).partition('.')[2])
        return isinstance(other, float) and round(other, digits) == value
    return False


def _check_sentence(rows) -> str:
    """What was tested, in one or two sentences; nothing when fewer than half of the checks say something."""
    passed, rest = sum(row[0] for row in rows), [row for row in rows if not row[0]]
    if passed < 2 or passed * 2 < len(rows):
        return ''
    text = f'Tested here: {passed} checks passed.'
    look = [f'`{call}` ' + (seen if seen.startswith(('raises', 'does not', 'cannot')) else f'returns `{seen}`') for _, call, seen in rest if '`' not in call + seen and len(call) < 160][:2]
    return text + (' Look at ' + ('this result' if len(look) == 1 else 'these results') + ' yourself: ' + '; '.join(look) + '.' if look else '')


def _without_rewritten_helpers(code: str) -> str:
    """The model often writes a ready-made helper again, wrongly (a first-come queue that ignores the
    costs). A definition with the same name and the same parameters is left out, so the tested one is used."""
    if not re.search(r'^def (?:cheapest|hint_holds)\(', code, re.M):
        return code
    try:
        body = ast.parse(code).body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return code
    lines = code.split('\n')
    for node in body:
        if isinstance(node, ast.FunctionDef) and (node.name, [arg.arg for arg in node.args.args]) in (
                ('cheapest', ['start', 'moves', 'done']), ('hint_holds', ['code', 'guess', 'right_place', 'wrong_place'])):
            lines[node.lineno - 1:node.end_lineno] = [''] * (node.end_lineno - node.lineno + 1)  # error lines keep their numbers
    return '\n'.join(lines)


def run_compute(code: str, cancelled=None, table: dict | None = None) -> CodeExecutionResult:
    """A calculation: the small in-process evaluator answers most in about a millisecond; a program it cannot hold
    (imports, break, lambda, recursion, big loops) runs in the compute worker."""
    code = _without_rewritten_helpers(code)
    quick = run_calculation(code, timeout_seconds=4.0 if table else 1.0, table=table)
    if quick.success or (table and len(table.get('rows') or []) > 20000):
        return quick
    full = run_python(code, helpers=True, echo=True, cancelled=cancelled, table=table)
    return full if full.returncode != 2 or not quick.error_message else CodeExecutionResult(
        False, stdout=full.stdout, error_message=full.error_message or quick.error_message, returncode=2)


if __name__ == '__main__' and COMPUTE_FLAG in sys.argv:
    compute_worker_main()
