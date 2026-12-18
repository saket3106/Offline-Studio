"""Is what was read enough to answer? One state per part of a request, worked out from the pages, without a model.

SUFFICIENT: a passage speaks about the part and holds the kind of thing it asks for (a year for "when", a figure for "how many").
INCOMPLETE: nothing read does; the research searches again for exactly that part.
CONFLICTING: sources give different values for it; that is told with the answer, and never settled by counting pages.

The kinds are those of question words, not of topics. The state decides whether another round is worth a question to the model;
it never decides what the answer is."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

SUFFICIENT,INCOMPLETE,CONFLICTING='SUFFICIENT','INCOMPLETE','CONFLICTING'

_MONTH=r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)'
_YEAR=re.compile(r'\b(?:1\d{3}|20\d\d)\b|\b\d{1,2}(?:st|nd|rd|th)\s+century\b|\b\d+\s*(?:BC|BCE|AD|CE)\b',re.I)
_DATE=re.compile(_YEAR.pattern+r'|\b'+_MONTH+r'\.?\s+\d{1,2}\b|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?'+_MONTH+r'\b|\b\d{4}-\d\d-\d\d\b',re.I)
_NUMBER=re.compile(r'\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|hundred|thousand|million|billion|half|zero|none)\b',re.I)
_NAME=re.compile(r"(?<![.!?:]\s)(?<!^)\b[A-Z][\w'’-]+|\b[A-Z][\w'’-]+\s+(?:(?:de|van|von|der|da|bin|al|of)\s+)*[A-Z][\w'’-]+|[^\x00-\u024f\W]{2,}")
KINDS=(('date',re.compile(r"^\W*(?:and\s+|since\s+)?when\b|\bwhen\s+(?:was|were|did|is|are|does|do|will|has|had|have)\b|\b(?:(?:in\s+)?(?:which|what)\s+(?:year|month|date|day|century)|(?:year|date)\s+of|how\s+old)\b",re.I),_DATE),
       ('number',re.compile(r"\bhow\s+(?:many|much|long|far|high|tall|deep|fast|big|large|old|often|heavy|hot|cold|wide)\b|\b(?:percentage|number|distance|height|depth|length|population|price|rate|speed|score|limit|maximum|minimum|port|size|temperature|value)\b",re.I),_NUMBER),
       ('name',re.compile(r"\b(?:who|whom|whose|where|(?:which|what)\s+(?:\w+\s+)?(?:country|city|state|person|company|university|team|club|author|king|president|film|novel|book|song|element|planet))\b",re.I),_NAME))


def wants(question):
    """The kinds of thing a question asks for: {'date','number','name'}; empty for "how does", "why", "explain"."""
    return [kind for kind,asked,_ in KINDS if asked.search(str(question))]


# How to do it and what the reader saw elsewhere are not things to find: "Use the web", "Read https://… and tell me", "I have read 59 and 60".
_MANNER=re.compile(r"https?://\S+|^\W*(?:please\s+)?(?:according\s+to|check|look(?:\s+(?:it\s+)?(?:up|in(?:to)?|at))?|read|search|use|research)\b[^:?]{0,40}?\b(?:web|internet|online|docs?|documentation|manual|site|page|reference|sources?|mdn)\b\s*(?:for|and|:|,)?|^\W*(?:look\s+up|read|research|search\s+for|find\s+out|(?:and\s+)?tell\s+me)\b",re.I)
_TOLD=re.compile(r"^\W*(?:i\s+(?:have|'ve|keep|find|found|saw|read)|(?:some|other|older|many|most|one|two)\s+(?:\w+\s+)?(?:pages?|sources?|sites?|articles?|books?|people)\b)|\b(?:sources?|studies)\s+(?:seem\s+to\s+)?(?:differ|disagree)\b",re.I)
_WHOLE_JOB=re.compile(r"\b(?:compare|table|list|overview|flowchart|diagram|steps|summar\w+|explain|describe|name\s+the|make|draw|versus|vs)\b",re.I)


def asked_of(question):
    """The question without how to look it up; empty when nothing to find is left."""
    if _TOLD.search(question):return ''
    before=None
    while before!=question:before=question;question=_MANNER.sub(' ',question).strip(' ,.:;')
    return question


def named(question):
    """What a part names, as stems: names, codes, figures. "which battle gave him the idea" names nothing a page can be checked for."""
    from research_evidence import _ASKING,_stems
    marked=[word for place,word in enumerate(re.findall(r"[^\s,;:!?()\"“”]+",str(question))) if place and word[:1].isupper() and word!='I' or re.search(r"\d|[_./-]\w|\w[A-Z]",word)]
    return _stems(' '.join(marked))-_ASKING


_LEANS=re.compile(r"\b(?:it|its|he|him|his|she|her|they|them|their|this|that|these|those)\b",re.I)


def _leans(place,question,own,names):
    """"what was it called before", "what stays untouched": a later part that means the subject named before it. Its words alone decide nothing."""
    return not names and bool(place and len(own)<=2 or _LEANS.search(question))


def _holds(kinds,text):return all(pattern.search(text) for kind,_,pattern in KINDS if kind in kinds)


def _windows(text):
    """Sentences, each with the one after it: "It opened in 1914." belongs to the canal named before it."""
    rows=[part.strip() for part in re.split(r'(?<=[.!?।])\s+|\n',str(text)) if part.strip()]
    return [row+' '+rows[i+1] if i+1<len(rows) else row for i,row in enumerate(rows)]


def assess(query,parts,sources,conflicts=()):
    """{'state','parts':[{'question','wants','state','sourceIds','passage'}]} for the web sources of one request."""
    from research_evidence import _ASKING,_stems
    questions=[str(part.get('question') or '').strip() for part in parts or ()]
    questions=[question for question in questions if question]
    planned=bool(questions)
    if not questions:
        from evidence_engine import split_question
        questions=split_question(str(query)) or [str(query)]
    rows=[]
    for place,question in enumerate(questions[:8]):
        question=asked_of(question)
        # A table or an explanation is not one sentence somewhere; a part with one word of its own leans on the part before it.
        if not question or not planned and (_WHOLE_JOB.search(question) or _WHOLE_JOB.search(str(query))):continue
        own=_stems(question)-_ASKING;kinds=wants(question);need=max(1,-(-len(own)*3//5)) if own else 0;held=[];best=(0,'');names=named(question)&own
        for source in sources:
            title=_stems(str(source.get('title','')));top=(0,'')
            for window in _windows(source.get('excerpt','')):
                here=own&_stems(window);hits=len(here)+.5*len((own&title)-here)
                # Pages say "must retry" for "has to be ready to": the names have to be there, the other words mostly.
                if here and (hits>=need or names and names<=here|title and hits>=.34*len(own)) and _holds(kinds,window) and hits>top[0]:top=(hits,window)
            if top[0]:
                held.append(source)
                if top[0]>best[0]:best=top
        sites={urlsplit(str(source.get('url',''))).hostname for source in held}
        rows.append({'question':question,'wants':kinds,'state':SUFFICIENT if held or not planned and (len(own)<2 or _leans(place,question,own,names)) else INCOMPLETE,'sourceIds':[source.get('id') for source in held][:4],'sites':len(sites),'passage':best[1][:240],
                     'published':next((str(source.get('published') or '') for source in held if source.get('published')),'')})
    state=INCOMPLETE if any(row['state']==INCOMPLETE for row in rows) else CONFLICTING if conflicts else SUFFICIENT
    return {'state':state,'parts':rows}


_WORK_OUT=re.compile(r"\bhow\s+(?:many|much)\s+(?:\w+\s+){0,2}(?:lie|lay|passed?|elapsed|are\s+there\s+between|between|separate|apart|older|younger|longer|shorter|higher|taller|deeper|larger|bigger|smaller|heavier|lighter|faster|slower|more|less|fewer|later|earlier|further|farther|closer)\b"
                     r"|\bby\s+how\s+(?:many|much|far)\b|\b(?:difference|ratio|gap|total|sum|average|combined)\s+(?:in|of|between)\b|\bhow\s+many\s+times\b|\bhow\s+old\s+(?:was|were|is)\b|\bat\s+what\s+age\b|\btogether\b[^?]*\bhow\s+(?:many|much)\b",re.I)


def to_work_out(query):
    """True when the pages give the figures and the answer is a calculation with them ("how many years lie between")."""
    return bool(_WORK_OUT.search(str(query)))


_TOTAL=re.compile(r"\b(?:in\s+total|total|altogether|in\s+all|all\s+together|overall|combined|sum\s+of|add(?:ed)?\s+up|(?:whole|entire|full)\s+\w+)\b",re.I)


def asks_total(query):
    """"How many hours in the whole week?": a figure the pages give in parts."""
    return bool(re.search(r"\bhow\s+(?:many|much|long)\b|\b(?:total|sum)\b",str(query),re.I) and _TOTAL.search(str(query)))


WORK_OUT_NOTE='\nThis answer has to be worked out. First write each figure or date needed, as its source states it, then the calculation, and only then the result.'


def memory_note(rows):
    """One line under an answer for figures no page states, or ''. Many of them mean a page kind that was misread, not a slip."""
    figures=list(dict.fromkeys(figure.rstrip(',.') for row in rows for figure in row['figures']))
    return f"Not stated on the pages read: {', '.join(figures[:4])}. Check {'this' if len(figures)==1 else 'these'} yourself." if 0<len(figures)<=4 else ''


def open_parts(result):
    """The questions no passage answers yet, as they are asked."""
    return [row['question'][:160] for row in result['parts'] if row['state']==INCOMPLETE]


_FIGURE=re.compile(r'(?<![\w.,/#:–-])\d[\d,]*(?:\.\d+)?(?![\w/:]|[.,]\d)')


def _figures(text):
    """{figure: it as written} without separators and closing zeros."""
    out={}
    for value in _FIGURE.findall(str(text)):
        plain=value.replace(',','').rstrip('.')
        out[plain.rstrip('0').rstrip('.') if '.' in plain else plain]=value
    return out


_N=r'\d+(?:,\d{2,3})*(?:\.\d+)?'
_U=r'(?:[ \u00a0]?(?:[A-Za-z°²³%]{1,14}))?(?:[ ]?\[[^\]\n]{1,20}\])?'
# Before it: no other operator. "**Sum:** 3 + 9", "- 3 + 9" and "* 3 + 9" at a line's start are bold and bullets.
_SUM=re.compile(rf'(?<![\w.,:/^(=+×÷−–-])(?<![^*]\*)(?<![^\n][=+×÷−–-] )(?<![^*\n]\* )(?P<left>{_N}{_U}(?:[ \u00a0]?[+×*÷−–-][ \u00a0]?{_N}{_U}){{1,5}})(?P<is>[ \u00a0]?(?:=|≈)[ \u00a0]?(?:\*\*)?)(?P<said>[−-]?{_N})(?![\w:/^]|[.,]\d)(?P<unit>[ \u00a0]?[A-Za-z°²³%]{{1,14}})?')


_CALLED_WRONG=re.compile(r"\b(?:wrong|incorrect\w*|mistake\w*|error|not|isn't|instead|rather|false|galat)\b|≠|गलत",re.I)


def checked_sums(answer,question=''):
    """The answer with its written calculations right (`_sums_once`), worked through again when a later one uses a corrected result."""
    fixes=[]
    for _ in range(4):
        answer,found=_sums_once(answer,question)
        if not found:break
        fixes+=found
    return answer,fixes


def _sums_once(answer,question):
    """(answer, corrections): every calculation written out in the answer is worked out again; a wrong result is put right, also
    where the answer repeats it ("higher by 3,067 metres … 6,962 m - 5,895 m = 3,067 m").

    Only what can be read without doubt: plain numbers, one unit for sums, no brackets, powers or code. A sum the user wrote, or one the line calls wrong,
    is being talked about and stays."""
    fixes=[]
    def number(text):return float(text.replace(',','').replace('−','-'))
    asked=re.sub(r'\s','',str(question));plain=re.sub(r'(?s)```.*?```|`[^`\n]*`|\$\$.*?\$\$|\\\[.*?\\\]',lambda m:'\x00'*len(m.group()),str(answer))
    for match in _SUM.finditer(plain):
        line=plain[plain.rfind('\n',0,match.start())+1:(plain+'\n').index('\n',match.end())]
        if _CALLED_WRONG.search(line) or re.sub(r'\s','',match.group('left')+match.group('is')+match.group('said')) in asked:continue
        left=re.sub(r'\[[^\]]*\]','',match.group('left'));values=re.findall(_N,left);signs=re.findall(r'(?<=[\w \u00a0°²³%])[+×*÷−–-](?=[ \u00a0]?\d)',left)
        units={unit.lower().rstrip('s') for unit in re.findall(r'[A-Za-z°²³%]+',left+' '+(match.group('unit') or ''))}
        if len(signs)!=len(values)-1 or units&{'bc','bce','x'}:continue
        sums=all(sign in '+−–-' for sign in signs);own={unit.lower().rstrip('s') for unit in re.findall(r'[A-Za-z°²³%]+',left)}
        # "2P + 100 = 130" is an equation to solve, "67 ÷ 4 = 16 remainder 3" is right as it stands.
        terms=len(re.findall(_N+r'[ \u00a0]?[A-Za-z°²³%]',left));result=(match.group('unit') or '').strip().lower().rstrip('s')
        if sums and own and (terms<len(values) or result not in own) or re.search(r'\d[A-Zabcnpqxyz]\b',left) or re.match(r'\W*(?:remainder|rest|r\s?\d|mod|and\s+a\s+remainder|with)',plain[match.end('said'):],re.I):continue
        if sums and len(own)>1 or '%' in units or not sums and any(sign in '−–-+' for sign in signs):continue
        total=number(values[0])
        for sign,value in zip(signs,map(number,values[1:])):
            if sign=='÷' and not value:break
            total=total+value if sign=='+' else total-value if sign in '−–-' else total*value if sign in '×*' else total/value
        else:
            said=match.group('said');places=len(said.partition('.')[2]);worth=number(said)
            # Rounded on the way ("≈ 3.1", "= 1,070") is not wrong; multiplied figures carry the rounding of their parts and units.
            loose=.51*10**-places if sums and '≈' not in match.group('is') else max(.51*10**-places,.02*abs(total))
            if '÷' in signs and worth==total//1:continue  # whole boxes: "75 ÷ 4 = 18"
            if abs(total-worth)<=loose or not sums and (not total or not .2<abs(worth/total)<5):continue
            if sums and abs(worth)>=100 and not worth%10 and abs(total-worth)<=.02*abs(total):continue
            places=max(places,max(len(value.partition('.')[2]) for value in values)) if sums else places
            right=f'{total:,.{places}f}' if ',' in left+said or abs(total)<1000 else f'{total:.{places}f}'
            fixes.append({'said':said,'right':right,'unit':(match.group('unit') or '').strip(),'sum':match.group('left')})
    text=str(answer)
    for fix in fixes:
        inputs=set(re.findall(_N,fix['sum']));said=re.escape(fix['said'])
        text=re.sub(rf"({re.escape(fix['sum'])}[ \u00a0]?(?:=|≈)[ \u00a0]?(?:\*\*)?){said}(?!\d)",lambda m:m.group(1)+fix['right'],text)
        # Elsewhere only a figure that is clearly the same one: three digits or more, or the same unit behind it.
        if fix['said'] not in inputs:
            behind='' if len(re.sub(r'\D','',fix['said']))>=3 else r'(?=[ \u00a0-]?'+re.escape(fix['unit'])+r'\b)' if fix['unit'] else r'(?!)'
            text=re.sub(rf'(?<![\w.,\[]){said}(?![\w\]]|[.,]\d){behind}' if not behind.startswith('(?=') else rf'(?<![\w.,\[]){said}(?![\]\d]|[.,]\d){behind}',lambda m:fix['right'],text)
    return text,fixes


def unstated(answer,sources,known=''):
    """[{'claim','figures'}]: sentences with a figure that stands in no source, not in `known` (question, notes, dates) and is not
    worked out from two figures that do. Such a figure comes from the model's memory; the pages cannot vouch for it.

    Figures below 10 are counts and list numbers, and rounded ones ("about 1,600" beside 1,642) are fair; code is left out."""
    passages=' '.join(' '.join([str(source.get('title','')),str(source.get('excerpt','')),str(source.get('published','')),*map(str,source.get('factEvidence') or [])]) for source in sources)
    stated=set()
    for value in re.findall(r'\d[\d,]*(?:\.\d+)?',passages+' '+str(known)):
        try:stated.add(float(value.replace(',','')))
        except ValueError:pass
    near=sorted(stated)
    def fair(value):
        from bisect import bisect_left
        place=bisect_left(near,value)
        if any(abs(other-value)<=max(.0051*abs(value),1e-9) for other in near[max(0,place-1):place+1] if not 1000<=value<=2200 or other==value):return True
        for digits in (1,2):  # 1,642 said as 1,600
            if value>=100 and any(other and float(f'{other:.{digits}g}')==value for other in near if .5*value<other<2*value):return True
        return False
    rows=[]
    text=re.sub(r'(?s)```.*?```|`[^`\n]*`|\$\$.*?\$\$|\\\[.*?\\\]|\[\d{1,2}\]|\x01\d+\x01|https?://\S+',' ',str(answer))
    for sentence in re.split(r'(?<=[.!?।])\s+|\n',text):
        own={plain:raw for plain,raw in _figures(sentence).items() if float(plain)>=10}
        missing=[(plain,raw) for plain,raw in own.items() if not fair(float(plain))]
        if not missing:continue
        beside=[float(plain) for plain in _figures(sentence) if fair(float(plain))]
        def worked_out(value):
            for a in beside:  # with a figure of the same sentence: "39 years as of 2026" from 1987
                for b in beside if 1000<=value<=2200 else near:  # a year is stated or it is not
                    for result in (a-b,a+b,a*b,a/b if b else None,100*(a-b)/b if b else None):
                        if result is not None and abs(result-value)<=.006*abs(value):return True
            return False
        missing=[raw for plain,raw in missing if not worked_out(float(plain))]
        if missing:rows.append({'claim':sentence.strip(' -*|#')[:200],'figures':missing})
    return rows
