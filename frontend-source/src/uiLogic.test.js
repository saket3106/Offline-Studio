import {test} from 'node:test';
import assert from 'node:assert/strict';
import {formatModelName,friendlyState,virtualRows,collapseDraftChats,shouldShowSources,usedMemorySources,commandActionKey,resolveTheme,commandMatches,qualityLabel,modelBlurb} from './uiLogic.js';
import {createDesktopAdapter,desktopCall} from './dataAccess.js';
test('model names preserve quantization separately and never infer capability',()=>{
 assert.deepEqual(formatModelName('Openai_Gpt Oss 20b'),{name:'GPT-OSS 20B',quantization:''});
 assert.equal(formatModelName('Qwen3-4B-Q4_K_M.gguf').quantization,'Q4_K_M');
 assert.equal(formatModelName('gpt-oss-20b-MXFP4.gguf').name,'GPT-OSS 20B');
 assert.deepEqual(['Q2_K','Q4_K_M','MXFP4','Q6_K','Q8_0','F16',''].map(qualityLabel),['Smaller, less exact','Balanced','Balanced','High quality','Full quality','Full quality','']);
 assert.equal(modelBlurb({name:'Qwen3-4B'}),'Everyday chat, writing and reasoning');
 assert.equal(friendlyState('present'),'Installed');assert.equal(friendlyState('custom'),'custom');
});
test('5000 images remain bounded and every last item is reachable',()=>{
 const top=virtualRows({count:5000,width:1000,height:600,scrollTop:0});assert(top.end<=24);assert.equal(top.start,0);
 const end=virtualRows({count:5000,width:1000,height:600,scrollTop:top.height-600});assert.equal(end.end,5000);assert(end.end-end.start<40);
 const narrow=virtualRows({count:2,width:100,height:400,scrollTop:0});assert.equal(narrow.columns,1);assert.equal(narrow.end,2);
 assert.equal(virtualRows({count:0,width:100,height:400,scrollTop:0}).height,0);
});
test('virtual lists clamp stale scroll positions after content shrinks',()=>{
 const list=virtualRows({count:5,width:800,height:500,scrollTop:50000,minWidth:100000,rowHeight:38,overscan:4});
 assert.equal(list.start,0);
 assert.equal(list.end,5);
 assert(list.start<=list.end);
 const gallery=virtualRows({count:5,width:1000,height:600,scrollTop:100000,rowHeight:248});
 assert.equal(gallery.start,0);
 assert.equal(gallery.end,5);
 const intermediate=virtualRows({count:400,width:800,height:500,scrollTop:1e9,minWidth:100000,rowHeight:38,overscan:4});
 assert(intermediate.start<intermediate.end);
 assert(intermediate.end<=400);
});
test('history collapses repeated unpinned new-chat drafts without deleting records',()=>{
 const chats=[
  {id:'a',title:'Project notes',updated:5},
  {id:'draft-1',title:'New chat',updated:4},
  {id:'draft-2',title:'New chat',updated:3},
  {id:'draft-3',title:'New chat',updated:2},
  {id:'pinned',title:'New chat',updated:1,pinned:true}
 ];
 const collapsed=collapseDraftChats(chats);
 assert.equal(collapsed.length,3);
 assert.equal(collapsed[1].isDraftGroup,true);
 assert.equal(collapsed[1].draftCount,3);
 assert.deepEqual(collapsed[1].draftIds,['draft-1','draft-2','draft-3']);
 assert.equal(chats.length,5);
 const withCurrent=collapseDraftChats(chats,'draft-2');
 assert.equal(withCurrent.find(c=>c.id==='draft-2')?.title,'New chat');
 assert.equal(withCurrent.find(c=>c.isDraftGroup)?.draftCount,2);
});
test('source chip requires usage evidence instead of retrieval alone',()=>{
 assert(!shouldShowSources({content:'Hello',metrics:{memory_sources:[{id:'S1'}]}}));
 assert(shouldShowSources({content:'Supported [S1]',metrics:{memory_sources:[{id:'S1'}]}}));
 assert(shouldShowSources({metrics:{memory_sources:[{id:'S2',used:true}]}}));
});
test('theme resolution follows system only for Auto',()=>{
 assert.equal(resolveTheme('auto',true),'light');assert.equal(resolveTheme('auto',false),'dark');assert.equal(resolveTheme('contrast',true),'dark');
 assert.equal(resolveTheme('dark',true),'dark');assert(commandMatches({label:'Settings Compute memory'},'memory settings'));assert(!commandMatches({label:'Models'},'voice'));
});
test('native adapter preserves binding, callback values and the event signal (checked per contract)',async()=>{
 const seen=[];const signal={fns:[],connect(fn){this.fns.push(fn)},disconnect(fn){this.fns=this.fns.filter(f=>f!==fn)}};const native={value:42,event:signal,get(cb){cb(this.value);},throws(){throw Error('native failure');}};
 const adapter=createDesktopAdapter(native);assert.equal(adapter,createDesktopAdapter(native));assert.equal(adapter.event,adapter.event);assert.equal(adapter.missing,undefined);
 const listener=raw=>seen.push(raw);adapter.event.connect(listener);signal.fns[0]('{"type":"libraryUpdated"}');assert.deepEqual(seen,['{"type":"libraryUpdated"}']);adapter.event.disconnect(listener);assert.equal(signal.fns.length,0);
 assert.equal(await desktopCall(adapter,'get'),42);assert.equal(await desktopCall(adapter,'missing'),null);await assert.rejects(desktopCall(adapter,'throws'),/native failure/);
});

test('source list exposes only independently used or actually cited memory evidence',()=>{
 const msg={content:'Result based on [S2]',metrics:{memory_sources:[
  {id:'S1',title:'retrieved but unused'}, {id:'S2',title:'cited'},
  {id:'S3',title:'explicitly used',used:true}
 ]}};
 assert.deepEqual(usedMemorySources(msg).map(s=>s.id),['S2','S3']);
 assert.equal(shouldShowSources(msg),true);
 assert.deepEqual(usedMemorySources({content:'Nothing cited',metrics:msg.metrics}).map(s=>s.id),['S3']);
 assert.deepEqual(usedMemorySources({content:'No sources',metrics:{memory_sources:[]}}),[]);
 assert.deepEqual(usedMemorySources({content:'[S1]',metrics:{memory_sources:[{id:'S1',used:false}]}}).map(s=>s.id),['S1']);
});
test('same-named conversations retain distinct command identities',()=>{
 const a={id:'chat-101',label:'Open chat: Notes'};
 const b={id:'chat-102',label:'Open chat: Notes'};
 assert.notEqual(commandActionKey(a),commandActionKey(b));
 assert.equal(commandActionKey({label:'Settings'}),'Settings');
});

test('research citation IDs are not shown in the answer text or table cells', async () => {
  const { linkCitations } = await import('./uiLogic.js');
  const sources = [{ id: 'K5379ff5a635b7b44', url: 'https://example.org/survey' }, { id: 'K4760e53a0e72714d', url: 'https://en.wikipedia.org/wiki/Grok_(chatbot%29' }];
  assert.equal(linkCitations('and efficiency K5379ff5a635b7b44.', sources), 'and efficiency.');
  assert.equal(linkCitations('a "Think" mode [K4760e53a0e72714d](https://en.wikipedia.org/wiki/Grok_(chatbot%29).', sources), 'a "Think" mode.');
  assert.equal(linkCitations('| Battery | 45 kWh [K5379ff5a635b7b44] / 30 kWh [K4760e53a0e72714d] |', sources), '| Battery | 45 kWh / 30 kWh |');
  assert.equal(linkCitations('budget option [K5379ff5a635b7b44][K4760e53a0e72714d].', sources), 'budget option.');
  assert.equal(linkCitations('Unknown Kaaaaaaaaaaaaaaaa here.', sources), 'Unknown here.');
  assert.equal(linkCitations('Plain answer with no ids.', []), 'Plain answer with no ids.');
});

test('code is never rewritten by citation cleanup (real app: "setTimeout(() =>" lost its parentheses)', async () => {
  const { linkCitations } = await import('./uiLogic.js');
  const code = 'Fix:\n\n```javascript\nsetTimeout(() => console.log(i), 0);\nx = 1  # aligned\n```\n\nCall `f()` .';
  assert.equal(linkCitations(code, []), code);
  const mixed = 'See K5379ff5a635b7b44 and run `main()`:\n\n```python\nmain()\n```';
  assert.equal(linkCitations(mixed, [{ id: 'K5379ff5a635b7b44', url: 'https://example.org/a' }]),
    'See and run `main()`:\n\n```python\nmain()\n```');
  assert.equal(linkCitations('Unknown (Kaaaaaaaaaaaaaaaa) then ```\nf()\n```', []), 'Unknown then ```\nf()\n```');
});

test('past-chat IDs become list numbers, ISO dates read naturally, invented web IDs are dropped', async () => {
  const { linkCitations, memorySourceLabel, usedMemorySources } = await import('./uiLogic.js');
  const mem = [{ id: 'M2060', title: 'Capital Of Japan', date: '2026-11-13T03:56:41+05:30', evidenceKind: 'ASSISTANT_CLAIM_UNVERIFIED' }, { id: 'M348', title: 'Geo', date: '2026-10-06', role: 'user' }];
  assert.equal(linkCitations('Tokyo was named on **2026-10-06** M348 and again [M2060, M348].', [], mem), 'Tokyo was named on **Oct 6, 2026** [2] and again [1][2].');
  assert.equal(memorySourceLabel(mem[0]), 'Capital Of Japan · Nov 13, 2026 · Assistant said');
  assert.equal(linkCitations('Apple M2 chips are fast.', [], mem), 'Apple M2 chips are fast.');
  assert.equal(linkCitations('Python 3.15 is current [K7]. Also K6 says so.', [{ id: 'K52e999c6c9b6128b', url: 'https://a' }]), 'Python 3.15 is current. Also says so.');
  assert.equal(usedMemorySources({ content: 'see M348 and [M2060, M2004]', metrics: { memory_sources: [...mem, { id: 'M2004' }, { id: 'M9' }] } }).length, 3);
});

test('python dunder names stay literal instead of turning bold', async () => {
  const {protectDunders} = await import('./uiLogic.js');
  assert.equal(protectDunders('3. expenses/__init__.py'), '3. `expenses/__init__.py`');
  assert.equal(protectDunders('Run it as __main__ or call __init__().'), 'Run it as `__main__` or call `__init__()`.');
  assert.equal(protectDunders('Already `__init__.py` here'), 'Already `__init__.py` here');
  assert.equal(protectDunders('```py\nclass A:\n    def __init__(self): pass\n```'), '```py\nclass A:\n    def __init__(self): pass\n```');
  assert.equal(protectDunders('This is __really__ important'), '`__really__` important'.replace(/^/, 'This is '));
  assert.equal(protectDunders('a **bold** word and snake_case_name'), 'a **bold** word and snake_case_name');
});

test('POLISH 1.3: unsent empty chats never show in Recents, even the current one', () => {
 const chats=[{id:'a',title:'Trip ideas'},{id:'draft',title:'New chat',empty:true},{id:'pin',title:'New chat',empty:true,pinned:true},{id:'sent',title:'New chat',empty:false}];
 const shown=collapseDraftChats(chats,'draft').map(c=>c.id);
 assert.deepEqual(shown,['a','pin','sent']);
});
import {errorRecovery} from './uiLogic.js';
test('F5: a missing-model error offers the Settings page it names, and nothing else does',()=>{
  assert.deepEqual(errorRecovery('Error: The chat model Qwen3-4B.gguf was not found at C:/m/Qwen3-4B.gguf. Fix in Settings ▸ Models.'),{label:'Fix in Settings ▸ Models',section:'Model Manager'});
  assert.deepEqual(errorRecovery('The speech recognition model base.en.bin was not found. Fix in Settings ▸ Voice input.'),{label:'Fix in Settings ▸ Voice input',section:'Voice Input'});
  assert.equal(errorRecovery('Error: the answer stopped.'),null);
  assert.equal(errorRecovery('Fix in Settings ▸ Nowhere.'),null);
  assert.equal(errorRecovery(),null);
});
test('an attachment alone gets a short visible request instead of a disabled Send',async()=>{
 const {attachmentOnlyPrompt}=await import('./uiLogic.js');
 assert.equal(attachmentOnlyPrompt([]),'');
 assert.equal(attachmentOnlyPrompt(),'');
 assert.equal(attachmentOnlyPrompt([{path:'C:/x/photo.JPG'}]),'Describe this image.');
 assert.equal(attachmentOnlyPrompt([{path:'a.png'},{name:'b.webp'}]),'Describe these images.');
 assert.equal(attachmentOnlyPrompt([{path:'report.pdf'}]),'Summarize this file.');
 assert.equal(attachmentOnlyPrompt([{path:'a.png'},{path:'notes.txt'}]),'Summarize these files.');
});

test("spokenPrefix reveals whole words in step with the voice", async () => {
  const { spokenPrefix } = await import("./uiLogic.js");
  const text = "Good morning! How can I help you today?";
  assert.equal(spokenPrefix(text, 0, 40), "");
  assert.equal(spokenPrefix(text, 40, 40), text);
  assert.equal(spokenPrefix(text, 2, 40), "Good");
  const half = spokenPrefix(text, 20, 40);
  // streamed speech: a longer reported length must not shrink what is already shown
  assert.equal(spokenPrefix(text, 12, 20), spokenPrefix(text, 12, 39));
  assert.ok(text.startsWith(half) && half.length >= 19 && half.length < text.length);
  assert.equal(text[half.length], " ");
  assert.equal(spokenPrefix(text, 10, 0), text);
  assert.equal(spokenPrefix("", 3, 9), "");
});

test('a recording attached without words asks for a summary with timestamps', async () => {
  const {attachmentOnlyPrompt}=await import('./uiLogic.js');
  assert.match(attachmentOnlyPrompt([{path:'C:/x/team call.m4a'}]), /^Summarize this recording/);
  assert.equal(attachmentOnlyPrompt([{path:'C:/x/report.pdf'}]), 'Summarize this file.');
});

import { markdownToPlainText } from "./uiLogic.js";
test("markdownToPlainText drops Markdown marks but keeps the words", () => {
  const md = "## Plan\n\n**Bold** and *italic* with `code` and [a link](https://x.test).\n\n- one\n- two\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```python\nprint(1)\n```\n\n> quoted";
  assert.equal(markdownToPlainText(md), "Plan\n\nBold and italic with code and a link.\n\n• one\n• two\n\nA\tB\n1\t2\n\nprint(1)\n\nquoted");
  assert.equal(markdownToPlainText("snake_case_name stays and 2*3*4 too"), "snake_case_name stays and 2*3*4 too");
  assert.equal(markdownToPlainText(""), "");
});
import {contextFitNote} from './uiLogic.js';
test('a turn shortened to fit says so in plain words; an untouched turn says nothing',()=>{
 assert.equal(contextFitNote({}),'');assert.equal(contextFitNote({prompt_fits:[{transformations:[]}]}),'');
 assert.equal(contextFitNote({prompt_fits:[{transformations:[{kind:'older_turns_dropped',message_count:2},{kind:'older_turns_dropped',message_count:2}]}]}),"To fit the model's memory, the oldest 4 messages were left out.");
 assert.equal(contextFitNote({prompt_fits:[{transformations:[{kind:'older_turns_dropped',message_count:1}]}]}),"To fit the model's memory, the oldest message was left out.");
 const both=contextFitNote({prompt_fits:[{transformations:[{kind:'document_excerpt_selected'}]},{transformations:[{kind:'tool_output_shortened'}]}]});
 assert.match(both,/most relevant parts/);assert.match(both,/background material was shortened/);
});

test('a memory reading redraws the app only when it moved or something else changed',async()=>{
  const {mergeModelHealth,samePlace}=await import('./uiLogic.js');const GB=1024**3,old={loaded:true,freeRamBytes:4*GB,freeGpuBytes:null,modelInspection:{a:1}};
  assert.equal(mergeModelHealth(old,{...old,freeRamBytes:4*GB+9e7,modelInspection:{a:1}}),old);
  for(const change of [{freeRamBytes:3*GB},{loaded:false},{freeGpuBytes:GB},{lastError:'x'},{modelInspection:{a:2}}])assert.notEqual(mergeModelHealth(old,{...old,...change}),old,JSON.stringify(change));
  // Crossing the low-memory line always shows, however small the step.
  const low={freeRamBytes:520*1024**2};assert.notEqual(mergeModelHealth(low,{freeRamBytes:500*1024**2}),low);
  assert.equal(samePlace({view:'library',chat:'a'},{view:'library',chat:'b'}),true);assert.equal(samePlace({view:'chat',chat:'a'},{view:'chat',chat:'b'}),false);assert.equal(samePlace({view:'chat',chat:''},{view:'chat'}),true);assert.equal(samePlace(undefined,{view:'chat'}),false);
});
