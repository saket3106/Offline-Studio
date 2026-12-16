"""Permission-gated, bounded public-web retrieval. No model or browser dependency."""
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, urljoin, urlencode,quote,parse_qs
import hashlib,html,http.client,ipaddress,json,os,re,socket,ssl,subprocess,threading,time


class ResearchError(RuntimeError):pass


@dataclass(frozen=True)
class NetworkGrant:
    request_id:str
    allowed:bool=False
    query_digest:str=''
    @classmethod
    def issue(cls,request_id,query):
        return cls(str(request_id),True,hashlib.sha256(str(query).encode()).hexdigest())
    def require(self):
        if not self.allowed:raise PermissionError('Strict Offline mode: external requests are disabled.')


def canonical_url(value):
    value=str(value).strip()
    if len(value)>4096 or re.search(r'[\x00-\x20\x7f\\]',value):raise ResearchError('Unsafe or oversized URL.')
    p=urlsplit(value)
    if p.scheme not in {'https','http'} or not p.hostname or p.username or p.password:raise ResearchError('Only credential-free HTTP(S) URLs are supported.')
    host=p.hostname.encode('idna').decode('ascii').lower().rstrip('.')
    if '%' in host or host in {'localhost','localhost.localdomain'} or host.endswith(('.localhost','.local','.internal')):raise ResearchError('Local/internal services are unavailable to research.')
    port=p.port or (443 if p.scheme=='https' else 80)
    if port not in {80,443}:raise ResearchError('Only public HTTP(S) service ports are supported.')
    authority=('['+host+']') if ':' in host else host
    if port!=(443 if p.scheme=='https' else 80):authority+=':'+str(port)
    return urlunsplit((p.scheme,authority,p.path or '/',p.query,''))


_NAT64=(ipaddress.ip_network('64:ff9b::/96'),ipaddress.ip_network('64:ff9b:1::/48'),ipaddress.ip_network('::/96'))


def address_is_public(ip):
    """True only for a globally routable address. Python counts NAT64 (64:ff9b::/96) and IPv4-compatible
    (::/96) addresses as global, so 64:ff9b::127.0.0.1 would reach this PC (review BUG-008)."""
    if isinstance(ip,str):ip=ipaddress.ip_address(ip)
    if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_private or ip.is_loopback
            or ip.is_link_local or ip.is_unspecified):return False
    if ip.version==6:
        embedded=[ip.ipv4_mapped,ip.sixtofour]
        if ip.teredo:embedded.extend(ip.teredo)
        if any(ip in net for net in _NAT64):embedded.append(ipaddress.IPv4Address(int(ip)&0xFFFFFFFF))
        if any(item is not None and not address_is_public(item) for item in embedded):return False
        if any(ip in net for net in _NAT64):return False  # translated or legacy addresses are never needed by research
    return True


def public_addresses(host,port,resolver=socket.getaddrinfo):
    addresses=sorted({item[4][0] for item in resolver(host,port,type=socket.SOCK_STREAM)})
    if not addresses:raise ResearchError('The website did not resolve.')
    for address in addresses:
        if not address_is_public(ipaddress.ip_address(address.split('%',1)[0])):raise ResearchError('Research cannot access private, reserved or internal addresses.')
    return addresses


class RobotsPolicy:
    """Bounded RFC 9309 path rules; per-request cache, no scripts or new dependency.

    Longest matching rule wins; allow wins a tie. Matching agent groups merge.
    Unknown extensions are ignored except crawl-delay, which is handled conservatively.
    """
    def __init__(self,text):
        self.groups=[];agents=[];rules=[];delay=0;has_rules=False
        for line in text.lstrip('\ufeff').splitlines():
            if len(line)>2048 or line.count('*')>8:raise ResearchError('Robots policy exceeds bounded parser limits; source declined.')
            line=line.split('#',1)[0].strip()
            if ':' not in line:continue
            key,value=(part.strip() for part in line.split(':',1));key=key.lower()
            if key=='user-agent':
                if has_rules:self.groups.append((agents,rules,delay));agents=[];rules=[];delay=0;has_rules=False
                agents.append(value.casefold())
            elif key in {'allow','disallow'} and agents:
                has_rules=True
                if value.startswith('/'):
                    pattern=self.normalize(value);anchored=pattern.endswith('$');pattern=pattern[:-1] if anchored else pattern
                    rules.append((len(pattern.replace('*','')),key=='allow',pattern.split('*'),anchored))
            elif key=='crawl-delay' and agents:
                has_rules=True
                try:delay=max(delay,float(value))
                except ValueError:pass
        if agents:self.groups.append((agents,rules,delay))
    @staticmethod
    def normalize(value):
        value=quote(value,safe="/%*?$=&:@!+,;~-._()'")
        def percent(match):
            number=int(match.group()[1:],16);char=chr(number)
            return char if char.isascii() and (char.isalnum() or char in '-._~') else '%'+format(number,'02X')
        return re.sub(r'%[a-fA-F0-9]{2}',percent,value)
    def can_fetch(self,agent,url):
        product=agent.split('/',1)[0].casefold();selected=[g for g in self.groups if product in g[0]]
        if not selected:selected=[g for g in self.groups if '*' in g[0]]
        # A crawler that cannot honor a server's delay within its bounded
        # lifecycle declines the source instead of silently ignoring it.
        if any(group[2]>0 for group in selected):return False
        p=urlsplit(url);path=self.normalize((p.path or '/')+('?' +p.query if p.query else ''))
        matches=[(size,allow) for _,rules,_ in selected for size,allow,parts,anchor in rules if self.match(path,parts,anchor)]
        return max(matches)[1] if matches else True
    @staticmethod
    def match(path,parts,anchor):
        # Literal segment search avoids regex backtracking on hostile policies.
        if not path.startswith(parts[0]):return False
        if len(parts)==1:return path==parts[0] if anchor else True
        position=len(parts[0])
        for index,part in enumerate(parts[1:],1):
            if anchor and index==len(parts)-1:return path.endswith(part) and len(path)-len(part)>=position
            found=path.find(part,position)
            if found<0:return False
            position=found+len(part)
        return True


class SafeWebClient:
    USER_AGENT='OfflineStudioResearch/1.0 (user-directed bounded research)'
    # robots.txt is a small file: a site that cannot serve it in 5 s is skipped rather than holding a reader.
    ROBOTS_TIMEOUT=5
    def __init__(self,grant,cancel=None,*,timeout=10,max_bytes=2_000_000,max_requests=18,deadline=None):
        self.grant=grant;self.cancel=cancel or threading.Event();self.timeout=max(.1,min(30,float(timeout)));self.max_bytes=min(8_000_000,max(1024,int(max_bytes)))
        self.max_requests=max_requests;self.requests=0;self.deadline=deadline or time.monotonic()+90;self.robots={}
        self.retries=1;self.retried=0
        self._count_lock=threading.Lock();self._robots_lock=threading.RLock();self._origin_locks={}
    def check(self):
        self.grant.require()
        if self.cancel.is_set():raise InterruptedError('Research cancelled.')
        if time.monotonic()>self.deadline:raise TimeoutError('Research time budget exhausted.')
    def _request(self,url,headers=None,limit=None,timeout=None):
        self.check();timeout=min(self.timeout,timeout or self.timeout)
        with self._count_lock:self.requests+=1;over=self.requests>self.max_requests
        if over:raise ResearchError('Research request budget exhausted.')
        p=urlsplit(canonical_url(url));port=p.port or (443 if p.scheme=='https' else 80)
        connection=http.client.HTTPConnection(p.hostname,port,timeout=timeout);done=threading.Event();out={};active={};abandoned=threading.Event()
        def execute():
            try:
                from netwatch.ledger import label_thread
                label_thread('Web search')  # this thread exists only for this request
                addresses=public_addresses(p.hostname,port)
                if abandoned.is_set():return
                self.check()
                # Connect to the validated IP itself. Rebinding cannot change the
                # destination between validation and connection. TLS still checks host/SNI.
                stream=socket.create_connection((addresses[0],port),timeout=timeout);active['socket']=stream
                if abandoned.is_set():stream.close();return
                if p.scheme=='https':
                    stream=ssl.create_default_context().wrap_socket(stream,server_hostname=p.hostname);active['socket']=stream
                if abandoned.is_set():stream.close();return
                self.check()
                connection.sock=stream
                request_headers={'User-Agent':self.USER_AGENT,'Accept':'text/html, application/json, application/pdf;q=0.9, text/plain;q=0.8','Accept-Encoding':'identity','Connection':'close'}
                if headers:request_headers.update(headers)
                connection.request('GET',urlunsplit(('','',p.path or '/',p.query,'')),headers=request_headers)
                response=connection.getresponse();maximum=min(limit or self.max_bytes,self.max_bytes)
                declared=response.getheader('Content-Length')
                if declared and (not declared.isdigit() or int(declared)>maximum):raise ResearchError('Download exceeds the configured byte limit.')
                encoding=response.getheader('Content-Encoding','identity').lower()
                if encoding not in {'identity',''}:raise ResearchError('Compressed responses are not accepted by the bounded reader.')
                body=bytearray()
                while True:
                    self.check();block=response.read(min(32768,maximum+1-len(body)))
                    if not block:break
                    body.extend(block)
                    if len(body)>maximum:raise ResearchError('Download exceeds the configured byte limit.')
                out.update(status=response.status,headers={k.lower():v for k,v in response.getheaders()},body=bytes(body),url=url)
            except BaseException as exc:out['error']=exc
            finally:
                # A cancel or TLS failure before the socket was handed to the connection would leak it (review BUG-024).
                opened=active.get('socket')
                if opened is not None and connection.sock is not opened:
                    try:opened.close()
                    except OSError:pass
                done.set()
        worker=threading.Thread(target=execute,daemon=True,name='bounded-public-web');worker.start();end=min(self.deadline,time.monotonic()+timeout)
        try:
            while not done.wait(.025):
                self.check()
                if time.monotonic()>end:raise TimeoutError('The website request timed out.')
            self.check()
            if 'error' in out:raise out['error']
            return out
        finally:
            abandoned.set()
            stream=active.get('socket')
            if stream:
                try:stream.shutdown(socket.SHUT_RDWR)
                except OSError:pass
            connection.close();worker.join(.1)
    def _request_again(self,url,headers,limit,robots):
        """One request, repeated after a short pause when the site was only busy or dropped the connection (502, 503, 504, reset).
        "Too many requests" is repeated only for a page whose site names a wait of at most two seconds. Refusals never are."""
        for attempt in range(max(0,int(self.retries))+1):
            last=attempt>=self.retries;pause=.6*2**attempt
            try:result=self._request(url,headers,limit)
            except (ConnectionResetError,ConnectionAbortedError,http.client.RemoteDisconnected,ssl.SSLEOFError):
                if last:raise
            else:
                wait=str(result['headers'].get('retry-after','')).strip();short=wait.isdigit() and int(wait)<=2
                busy=result['status'] in {502,503,504} and (short or not wait) or result['status']==429 and robots and short
                if last or not busy:return result
                if short:pause=max(pause,int(wait))
            if time.monotonic()+pause+1>self.deadline:raise ResearchError('Website was busy and the research time is nearly used up.')
            self.retried+=1
            if self.cancel.wait(pause):raise InterruptedError('Research cancelled.')
    def fetch(self,url,*,headers=None,limit=None,robots=True):
        self.check();current=canonical_url(url)
        for _ in range(5):
            self.check()
            if robots:self.check_robots(current)
            result=self._request_again(current,headers,limit,robots)
            if result['status'] in {301,302,303,307,308}:
                location=result['headers'].get('location')
                if not location:raise ResearchError('Redirect omitted its destination.')
                following=canonical_url(urljoin(current,location))
                if urlsplit(following).netloc!=urlsplit(current).netloc:headers=None
                if urlsplit(current).scheme=='https' and urlsplit(following).scheme!='https':raise ResearchError('HTTPS downgrade redirect rejected.')
                current=following;continue
            if not 200<=result['status']<300:raise ResearchError('Website returned HTTP '+str(result['status']))
            result['url']=current;result['sha256']=hashlib.sha256(result['body']).hexdigest();return result
        raise ResearchError('Website redirect limit exceeded.')
    def check_robots(self,url):
        # One lock per site (2026-11-15): a single lock held across the robots download made parallel page
        # readers wait on each other's slow sites. Each site's policy is still fetched once.
        p=urlsplit(url);origin=urlunsplit((p.scheme,p.netloc,'/','',''))
        with self._robots_lock:lock=self._origin_locks.setdefault(origin,threading.Lock())
        with lock:return self._check_robots(url)
    def _check_robots(self,url):
        p=urlsplit(url);origin=urlunsplit((p.scheme,p.netloc,'/','',''))
        if origin not in self.robots:
            # Robots is checked with the same pinned public network boundary.
            current=urljoin(origin,'robots.txt')
            for _ in range(4):
                response=self._request(current,limit=100_000,timeout=self.ROBOTS_TIMEOUT)
                if response['status'] in {301,302,303,307,308}:
                    location=response['headers'].get('location')
                    if not location:raise ResearchError('Robots redirect omitted its destination.')
                    following=canonical_url(urljoin(current,location))
                    if urlsplit(current).scheme=='https' and urlsplit(following).scheme!='https':raise ResearchError('Robots HTTPS downgrade redirect rejected.')
                    if not urlsplit(following).path.rstrip('/').endswith('robots.txt'):
                        response={'status':404,'headers':{},'body':b''};break
                    current=following;continue
                break
            else:raise ResearchError('Robots redirect limit exceeded.')
            if response['status'] in {404,410}:self.robots[origin]=None
            elif response['status'] in {401,403}:raise ResearchError('Website denies automated reading.')
            elif response['status']!=200:raise ResearchError('Robots policy unavailable; source was not fetched.')
            elif not response['headers'].get('content-type','').lower().startswith('text/plain'):
                # A redirect to a non-robots page is not a policy document.
                self.robots[origin]=None
            else:
                self.robots[origin]=RobotsPolicy(response['body'].decode('utf-8','replace'))
        parser=self.robots[origin]
        if parser and not parser.can_fetch(self.USER_AGENT,url):raise ResearchError('Website robots policy disallows this page.')


_SOFT='\x02'  # between two inline elements: a space only where two words would touch


def joined(parts):
    """The pieces of text between the tags as a reader sees them. With a space at every tag, pages read "Montevideo , Uruguay" and
    "( FIFA ) , the sport", and a sentence quoted from them was not found again (2026-12-05)."""
    text=re.sub(r'(?<=[\w)%\]”’.!?…])\x02+(?=[\w(\[₹$€£“‘])',' ',''.join(parts))
    return re.sub('[\x02\xad\u200b\u200e\u200f\u2060\ufeff]','',text)  # and what no reader sees: soft hyphens, marks of no width


def _cell_text(parts):
    return re.sub(r'\s+',' ',joined(parts)).strip()


def _raised(before,content):
    """How a superscript reads in plain text: "10^6", "m^2", "21st"; a footnote mark keeps its space."""
    if re.fullmatch(r'[−–-]\d{1,3}|\d{1,3}',content) and (content[0] in '−–-' or re.search(r'(?:\d|[)\]]|\b(?:[a-zA-Z]|mm|cm|dm|km|ft|mi|yd|kg|mol|Pa|rad))$',before)):return '^'+content
    return content if content.casefold() in {'st','nd','rd','th'} and before[-1:].isdigit() else ' '+content


_ACCENTS={'^':'hat','ˆ':'hat','¯':'bar','‾':'bar','―':'overline','→':'vec','˙':'dot','¨':'ddot','~':'tilde','˜':'tilde','⏞':'overbrace','⏟':'underbrace'}


def mathml_tex(node):
    """A formula given as MathML, written as TeX. Read as plain text, r = 2GM/c² came out as "r s = 2 G M c 2" (2026-12-05)."""
    tag,kids=node
    if tag in {'annotation','annotation-xml'}:return ''
    if tag in {'mi','mn','mo','mtext','ms'}:
        text=' '.join(''.join(kid for kid in kids if isinstance(kid,str)).split())
        if tag=='mtext' and re.search(r'[A-Za-z]{2}',text):return '\\text{'+text+'}'
        if tag=='mi' and re.fullmatch(r'(?:sin|cos|tan|log|ln|exp|lim|max|min|det|arg)',text):return '\\'+text
        return '' if text in {'⁡','⁢','⁣'} else text
    parts=[mathml_tex(kid) for kid in kids if not isinstance(kid,str)]
    def at(index):return parts[index].strip() if index<len(parts) else ''
    def base():return at(0) if len(at(0))<2 or re.fullmatch(r'\\\w+',at(0)) else '{'+at(0)+'}'
    if tag=='mfrac':return f'\\frac{{{at(0)}}}{{{at(1)}}}'
    if tag=='msqrt':return '\\sqrt{'+' '.join(parts).strip()+'}'
    if tag=='mroot':return f'\\sqrt[{at(1)}]{{{at(0)}}}'
    if tag=='msup':return f'{base()}^{{{at(1)}}}'
    if tag=='msub':return f'{base()}_{{{at(1)}}}'
    if tag in {'msubsup','munderover'}:return f'{base()}_{{{at(1)}}}^{{{at(2)}}}'
    if tag=='mover':return f'\\{_ACCENTS[at(1)]}{{{at(0)}}}' if at(1) in _ACCENTS else f'\\overset{{{at(1)}}}{{{at(0)}}}'
    if tag=='munder':return f'{base()}_{{{at(1)}}}'
    if tag=='mtr':return ' & '.join(part.strip() for part in parts)
    if tag=='mtable':return '\\begin{matrix}'+' \\\\ '.join(parts)+'\\end{matrix}'
    if tag=='mfenced':return '('+', '.join(part.strip() for part in parts)+')'
    return ' '.join(part for part in parts if part.strip())


def _shown_formula(attrs,tree,tex):
    """The formula as "$…$" in the page's text: its TeX source where the page gives one, otherwise from its MathML."""
    if not tex:
        try:tex=json.loads(attrs.get('data-mw') or '{}').get('body',{}).get('extsrc','')
        except (ValueError,AttributeError):tex=''
    tex=tex or attrs.get('alttext','') or mathml_tex(tree)
    tex=re.sub(r'^\{\\(?:displaystyle|textstyle)\s*(.*)\}$',r'\1',' '.join(tex.split())).strip();end=re.search(r'[\s.,;]*$',tex).group(0)
    tex=tex[:len(tex)-len(end)] if end else tex
    return f' ${tex}${end.strip()[:1]} ' if tex else ' '


def row_line(name,cells):
    """A table row as it stands in the page's text: "2024 — Host city: Paris; Top nation: United States"."""
    shown='; '.join(f'{column}: {value}' if column else value for column,value in cells)
    return f'{name} — {shown}' if name and shown else shown or name


def table_rows(rows,head=None):
    """A table's rows below its head as (name, [(column, value)…], line), so each value stays with its row and column.

    Measured 2026-11-15: the old reader joined cells with spaces, so a 3-column spec table read
    'Battery 30 kWh 45 kWh' and the second figure lost its variant. A heading that spans the table has no values."""
    rows=[row for row in rows if any(cell for cell in row)][:400]
    if not rows:return []
    width=max(2,max(len(row) for row in rows));rows=[row+['']*(width-len(row)) for row in rows]
    # One heading over the first columns ("Model" over "Date" and "Announced"): together they name the row.
    names=next((index for index in range(1,width) if rows[0][index]!=rows[0][0]),width) if head and width>3 else 1
    if 1<names<=min(3,width-2):
        rows=[[' – '.join(dict.fromkeys(filter(None,row[:names])))]+row[names:] for row in rows];width-=names-1
        rows[0][0]=rows[0][0] or ''
    if width<=2:
        pairs=[(row[0],[(rows[0][1] if head else '',row[1])] if row[1] else [],f'{row[0]}: {row[1]}' if row[0] and row[1] else row[0] or row[1]) for row in rows]
        return [('',[],pairs[0][2])]+pairs[1:] if head else pairs
    # The first row is the column header when it was written with <th> cells, or its first cell is empty.
    header=rows[0] if (head if head is not None else rows[0][0]=='') else None;out=[]
    for row in rows[1:] if header else rows:
        values=[(header[i] if header and header[i] else '',row[i]) for i in range(1,width) if row[i]]
        if not values or width>3 and row[0] and len(set(row))==1:  # a heading inside the table spans every column
            if row[0]:out.append((row[0],[],row[0]))
            continue
        out.append((row[0],values,row_line(row[0],values)))
    return out


def table_lines(rows,caption='',head=None):
    """The lines a table becomes in the page's text, its caption first."""
    lines=[line for _,_,line in table_rows(rows,head)]
    return ['Table: '+caption]+lines if caption and lines else lines


_LD_TYPES={'product','car','vehicle','motorcycle','individualproduct','productmodel','softwareapplication','mobileapplication',
           'webapplication','videogame','book','offer','aggregateoffer','motorizedbicycle','busorcoach','drug','dataset'}
_LD_SKIP={'@context','@id','image','logo','url','sameas','review','aggregaterating','potentialaction','mainentityofpage','publisher','author',
          'description','breadcrumb','itemlistelement','thumbnailurl','contenturl','embedurl','hasmerchantreturnpolicy','shippingdetails','seller'}


def _ld_value(value,depth=0):
    if depth>3:return ''
    if isinstance(value,(str,int,float)):return str(value)[:200]
    if isinstance(value,list):return ', '.join(filter(None,(_ld_value(v,depth+1) for v in value[:6])))
    if isinstance(value,dict):
        if 'value' in value or 'minValue' in value:
            number=value.get('value',' to '.join(str(value[k]) for k in ('minValue','maxValue') if k in value))
            return f"{number} {value.get('unitText') or value.get('unitCode') or ''}".strip()
        if 'price' in value or 'lowPrice' in value:
            price=value.get('price') or ' to '.join(str(value[k]) for k in ('lowPrice','highPrice') if k in value)
            return f"{value.get('priceCurrency','')} {price}".strip()
        return value.get('name','') if isinstance(value.get('name',''),str) else ''
    return ''


def jsonld_lines(raw):
    """Product and specification facts a page publishes as schema.org JSON-LD (scripts were dropped before)."""
    try:data=json.loads(raw)
    except (ValueError,TypeError):return []
    lines=[];stack=[data] if not isinstance(data,list) else list(data)
    while stack and len(lines)<40:
        node=stack.pop(0)
        if isinstance(node,list):stack.extend(node[:20]);continue
        if not isinstance(node,dict):continue
        if '@graph' in node:stack.extend(node['@graph'][:20] if isinstance(node['@graph'],list) else []);continue
        kinds={str(kind).lower() for kind in (node.get('@type') if isinstance(node.get('@type'),list) else [node.get('@type')])}
        if not kinds&_LD_TYPES:continue
        name=_ld_value(node.get('name',''))
        facts=[]
        for key,value in node.items():
            if key.lower() in _LD_SKIP or key=='@type' or key=='name':continue
            if key=='additionalProperty' and isinstance(value,list):
                facts+=[f"{_ld_value(p.get('name'))}: {_ld_value(p)}" for p in value[:30] if isinstance(p,dict) and p.get('name')]
                continue
            if key=='offers':
                shown=_ld_value(value if not isinstance(value,list) else (value[0] if value else ''))
                if shown:facts.append('price: '+shown)
                continue
            shown=_ld_value(value)
            if shown:facts.append(re.sub(r'(?<=[a-z])(?=[A-Z])',' ',key).lower()+': '+shown)
        if facts:lines.append(f"Structured data{' for '+name if name else ''}: "+'; '.join(facts[:30]))
    return lines


class _Below(str):
    """The text of a table cell that reaches down into the rows below it (rowspan)."""


class _Wide(str):
    """The text of a table cell in the further columns it reaches over (colspan)."""


_SCORE=re.compile(r'\d{1,3}\s*[–:-]\s*\d{1,3}(?:\s*\([^()]{1,40}\)){0,2}|v(?:s?\.?|ersus)',re.I)
_ROUND=re.compile(r"\b(?:(?:quarter|semi|pre|eighth|conference )?-?\s?finals?|championships?|round|play-?offs?|last \d+|third[ -]place)\b",re.I)


def match_rows(rows):
    """The box of one match: "Argentina 1–1 Ecuador", then who scored and the penalties.

    Read as a table with column names it said "Martínez 35' — 1–1: Report; Ecuador: Rodríguez 90'": the home side was nowhere (2026-12-05)."""
    home,score,away=rows[0][:3];lines=[f'{home} {score} {away}'];penalties=False
    for row in rows[1:]:
        left,middle,right=(row+['','',''])[:3]
        if left and left==middle==right:penalties=bool(re.match(r'penalt',left,re.I));continue
        who='; '.join(f'{side}: {text}' for side,text in ((home,left),(away,right)) if text)
        if penalties and _SCORE.fullmatch(middle):lines[0]+=f' ({middle} on penalties)'
        if who:lines.append(('Penalties: ' if penalties else '')+who)
    return [('',[],line) for line in lines]


def bracket_rows(rows):
    """The matches of a tournament's bracket, round by round; [] for another table.

    Each side stands beside the next round's, so reading along the rows put sides together that never met (2026-12-05)."""
    def own(row):return [(column,cell) for column,cell in enumerate(row) if cell and not isinstance(cell,(_Below,_Wide))]
    first=next((index for index,row in enumerate(rows[:3]) if sum(bool(_ROUND.search(cell)) for _,cell in own(row))>1),None)
    if first is None or len(rows)<5:return []
    starts=own(rows[first]);rounds=[[name,[]] for _,name in starts];now=[name for _,name in starts]
    over=sum(column+1<len(rows[first]) and isinstance(rows[first][column+1],_Wide) for column,_ in starts)  # a round's name stands over its sides and their scores
    tall=sum(any(isinstance(cell,_Below) and cell for cell in row[1:]) for row in rows[first+1:])>=.4*(len(rows)-first-1)
    if not _ROUND.search(starts[0][1]) or not tall and (len(starts)<3 or over<len(starts)-1):return []  # "Year; Hosts; Final" is a list of finals
    for row in rows[first+1:]:
        entries={}
        for column,cell in own(row):
            place=max([index for index,(start,_) in enumerate(starts) if start<=column],default=0);entries.setdefault(place,[]).append(cell)
        for place,cells in entries.items():
            matches=rounds[place][1]
            if len(cells)==1 and _ROUND.search(cells[0]) and len(cells[0])<40:now[place]=cells[0];matches.append([now[place],'',[]]);continue
            if len(cells)==1 and not re.search(r'\d\W*$',cells[0]) or len(cells)==1 and re.search(r'[–-]\s|\b(?:19|20)\d\d\b|'+_MONTHS,cells[0]):matches.append([now[place],cells[0],[]]);continue
            if not matches or len(matches[-1][2])>1:matches.append([now[place],'',[]])
            matches[-1][2].append(' '.join(cells))
    lines=[name+(f' ({where})' if where else '')+': '+' v '.join(sides) for _,matches in rounds for name,where,sides in matches if sides]
    return [('',[],line) for line in lines] if len(lines)>2 else []


_MONTHS=r'\b(?:jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec)[a-z]*\b'


def merged_head(rows,count):
    """Rows of a table whose head has two or three lines ("Term of office" over "Took office" and "Left office") with one head line."""
    count=min(count,3)
    if count<2 or len(rows)<=count or any(len(set(row))==1 for row in rows[1:count]):return rows
    width=max(len(row) for row in rows[:count]);head=[]
    for column in range(width):
        names=dict.fromkeys(str(row[column]) for row in rows[:count] if column<len(row) and row[column])
        head.append(' '.join(names))
    return [head]+rows[count:]


_BLOCKS={'p','div','article','section','main','aside','h1','h2','h3','h4','h5','h6','li','ul','ol','tr','br','dl','dt','blockquote','pre','figure','figcaption','hr','details','summary'}
# What an encyclopedia page (MediaWiki) carries beside its text: footnote marks and lists, edit links, navigation boxes, notices.
_WIKI_EXTRAS=re.compile(r'(?:^|\s)(?:reference|references|reflist|mw-references-wrap|mw-editsection|navbox\S*|navbar\S*|vertical-navbox|sidebar|catlinks|printfooter|mw-jump-link|noprint|ambox|toc|mw-indicators|mw-empty-elt|sortkey)(?:\s|$)')
_VOID={'area','base','br','col','embed','hr','img','input','link','meta','source','track','wbr'}


class PageExtractor(HTMLParser):
    DROP={'script','style','nav','footer','header','form','svg','noscript','template'}
    def __init__(self,url):
        super().__init__(convert_charrefs=True);self.url=url;self.skip=0;self.title=False;self.title_parts=[];self.parts=[];self.images=[];self.published='';self.canonical=url
        self.tables=[];self.table_count=0;self.read_tables=[];self.headings={};self.heading=None;self.ld=None;self.ld_lines=[];self.caption=False;self.wiki=False;self.extra=None;self.math=None;self.small=None;self.long_tables=[]
    def handle_starttag(self,tag,attrs):
        attrs={key:(value if value is not None else '') for key,value in attrs}  # <meta property> has no value
        if self.extra:  # inside something that is not the page's text
            if tag==self.extra[0]:self.extra[1]+=1
            return
        if self.math is not None:
            self.math['take']=tag=='annotation' and 'tex' in attrs.get('encoding','')
            if len(self.math['open'])<40 and tag not in _VOID|{'mspace','none','mprescripts'}:
                node=(tag,[]);self.math['open'][-1][1].append(node);self.math['open'].append(node)
            return
        if tag=='math' and not self.skip:self.math={'attrs':attrs,'tex':[],'take':False,'open':[('math',[])]};self.math['tree']=self.math['open'][0];return
        if tag=='meta' and attrs.get('name','').lower()=='generator' and attrs.get('content','').startswith('MediaWiki'):self.wiki=True
        named=attrs.get('class','')
        if tag not in _VOID and tag not in {'html','body'} and ('katex-html' in named or self.wiki and (_WIKI_EXTRAS.search(named) or 'display:none' in attrs.get('style','').replace(' ','') and 'mwe-math' not in named)):
            self.extra=[tag,1];return
        if tag=='script' and str(attrs.get('type','')).lower()=='application/ld+json' and not self.skip:self.ld=[]
        if tag in self.DROP:self.skip+=1
        if tag=='title':self.title=not ''.join(self.title_parts).strip()  # the page's own title only: drawings inside a page carry titles too ("Search", "Close")
        if tag=='meta':
            key=attrs.get('property',attrs.get('name','')).lower();content=attrs.get('content','')
            if key in {'article:published_time','date','datepublished'}:self.published=content[:100]
            if key in {'og:image','twitter:image'}:self.add_image(content,attrs.get('alt',''))
        if tag=='img':self.add_image(attrs.get('src',''),attrs.get('alt',''))
        if tag=='link' and attrs.get('rel','').lower()=='canonical':
            try:
                candidate=canonical_url(urljoin(self.url,attrs.get('href','')))
                if urlsplit(candidate).hostname==urlsplit(self.url).hostname:self.canonical=candidate
            except (ValueError,ResearchError):pass
        if self.skip:return
        if not self.tables and re.fullmatch(r'h[1-6]',tag):self.heading=(int(tag[1]),len(self.parts))
        if tag=='table':
            if self.tables and self.tables[-1]['cell'] is not None:self.tables[-1]['cell'].append(' ')  # nested: its text joins the outer cell
            self.tables.append({'rows':[],'row':None,'cell':None,'caption':[],'span':1,'reach':1,'th':True,'heads':0,'below':{},'above':{},'own':0});return
        if self.tables:
            table=self.tables[-1]
            if tag=='tr':self._end_row(table);self._begin_row(table)
            elif tag in {'td','th'}:
                self._end_cell(table)
                if table['row'] is None:self._begin_row(table)
                if tag=='td':table['th']=False
                wide,deep=(int(attrs[name]) if str(attrs.get(name) or '').isdigit() else 1 for name in ('colspan','rowspan'))
                table['cell']=[];table['span']=max(1,min(60,wide));table['reach']=max(1,min(200,deep or 200))
            elif tag=='caption':self.caption=True
            elif tag in {'sup','sub'}:self._small(tag)
            elif (into:=self._into()) is not None:into.append(' ' if tag in _BLOCKS else _SOFT)
            return
        if tag=='dd':  # "Boot space: 350 litres", the colon joined to its term
            last=next((i for i in range(len(self.parts)-1,-1,-1) if self.parts[i].strip(' \n\t\r\x02')),None)
            if last is not None:self.parts[last]=self.parts[last].rstrip()+': '
        if tag in {'sup','sub'}:self._small(tag)
        elif tag!='wbr':self.parts.append('\n' if tag in _BLOCKS else _SOFT)
    def _into(self):
        """Where text goes now: a caption, a table cell, the page, or nowhere (between two cells)."""
        if not self.tables:return self.parts
        return self.tables[-1]['caption'] if self.caption else self.tables[-1]['cell']
    def _small(self,tag):
        into=self._into();self.small=(tag,into,len(into)) if into is not None else None
    def _small_done(self,tag):
        """"H<sub>2</sub>O" and "10<sup>6</sup>" read "H 2 O" and "10 6" before (2026-12-05)."""
        kind,into,start=self.small;self.small=None
        if kind!=tag or into is not self._into() or len(into)<start:return
        content=re.sub(r'\s+',' ',joined(into[start:])).strip();before=joined(into[max(0,start-3):start])
        if not content:return
        into[start:]=[content if tag=='sub' and re.fullmatch(r'\S{1,6}',content) and re.search(r'[\w)\]]$',before) else _raised(before,content)]
    @staticmethod
    def _begin_row(table):
        table['row']=[];table['th']=True;table['own']=0;table['above'],table['below']=table['below'],{}
    @staticmethod
    def _from_above(table):
        """Cells of earlier rows that reach into this one. Without them every value after such a cell stood one column too far left:
        a host country under "Year", a score under "Winner" (2026-12-05)."""
        row=table['row']
        while len(row) in table['above']:
            left,text=table['above'].pop(len(row))
            if left>1:table['below'][len(row)]=(left-1,text)
            row.append(_Below(text))
    def _end_cell(self,table):
        if table['cell'] is not None and table['row'] is not None:
            self._from_above(table);text=_cell_text(table['cell']);start=len(table['row']);cells=[text]+self._rest(table,text,start);table['row'].extend(cells);table['own']+=1
            if table['reach']>1:table['below'].update({start+index:(table['reach']-1,cell[:160]) for index,cell in enumerate(cells)})
        table['cell']=None;table['span']=1;table['reach']=1
    def _end_row(self,table):
        self._end_cell(table)
        if table['row'] is not None:
            self._from_above(table)
            while table['above']:  # columns further right that are still covered
                column=min(table['above'])
                if column<len(table['row']):  # a wide cell of this row lies over it (the bracket of a tournament; it looped for ever, 2026-12-05)
                    left,text=table['above'].pop(column)
                    if left>1:table['below'].setdefault(column,(left-1,text))
                    continue
                table['row'].extend(['']*(column-len(table['row'])));self._from_above(table)
            if table['own']:
                if table['th'] and table['heads']==len(table['rows']):table['heads']+=1
                table['rows'].append(table['row'])
        table['row']=None
    @staticmethod
    def _rest(table,text,start):
        """The other columns of a cell that spans several: the same value again, but a row's own name only once ("Total" over four columns)."""
        return [_Wide('' if start==0 and not table['th'] else text)]*(table['span']-1)
    @staticmethod
    def _table_rows(table):
        """(rows, whether the first one names the columns). Without such a row a cell that spans the first column is the heading of a
        group ("Network" beside its bands on a phone's page) and stays out of the rows below it."""
        rows=table['rows'];width=max((index+1 for row in rows for index,cell in enumerate(row) if not isinstance(cell,_Wide)),default=0)
        rows=[row[:width] for row in rows]  # a heading with colspan="100" makes no hundred columns
        if table['heads']:return merged_head(rows,table['heads']),True
        if len(rows)>5 and sum(any(isinstance(cell,_Below) and cell for cell in row[1:]) for row in rows)>=.4*len(rows):  # boxes laid out side by side: each is said once
            return [[cell for cell in row if not isinstance(cell,(_Below,_Wide))] for row in rows],False
        return [row[1:] if isinstance(row[0],_Below) else row for row in rows],False
    def handle_endtag(self,tag):
        if tag=='script' and self.ld is not None:
            self.ld_lines+=jsonld_lines(''.join(self.ld)[:200_000]);self.ld=None
        if self.extra:
            if tag==self.extra[0]:
                self.extra[1]-=1
                if not self.extra[1]:self.extra=None
            return
        if self.math is not None:
            if tag=='math':math,self.math=self.math,None;self.handle_data(_shown_formula(math['attrs'],math['tree'],''.join(math['tex'])))
            elif any(node[0]==tag for node in self.math['open'][1:]):
                while self.math['open'].pop()[0]!=tag:pass
                self.math['take']=False
            return
        if self.small and tag in {'sup','sub'} and not self.skip:self._small_done(tag);return
        if tag in self.DROP:self.skip=max(0,self.skip-1)
        if tag=='title':self.title=False
        if self.skip:return
        if not self.tables:
            if self.heading and tag=='h'+str(self.heading[0]):
                level,start=self.heading;self.heading=None
                self.headings={**{number:text for number,text in self.headings.items() if number<level},level:_cell_text(self.parts[start:])[:160]}
            self.parts.append(_SOFT);return
        table=self.tables[-1]
        if tag in {'td','th'}:self._end_cell(table)
        elif tag=='tr':self._end_row(table)
        elif tag in {'thead','tbody','tfoot'}:self._end_row(table);table['below']={}  # no cell reaches out of its part of the table
        elif tag not in {'caption','table'}:
            if (into:=self._into()) is not None:into.append(' ' if tag in _BLOCKS else _SOFT)
        elif tag=='caption':self.caption=False
        elif tag=='table':
            self._end_row(table);self.tables.pop();rows,head=self._table_rows(table)
            match=head and len(rows[0])==3 and _SCORE.fullmatch(rows[0][1]) and rows[0][0] and rows[0][2];drawn=match_rows(rows) if match else bracket_rows(table['rows'])
            caption=_cell_text(table['caption']);found=drawn or table_rows(rows,head);lines=(['Table: '+caption] if caption and found else [])+[line for _,_,line in found]
            if self.tables and self.tables[-1]['cell'] is not None:self.tables[-1]['cell'].append(' '+' '.join(lines)+' ')
            else:
                self.table_count+=1;self.parts.append('\n'+'\n'.join(lines)+'\n')
                if len(self.parts[-1])>12_000:self.long_tables.append(len(self.parts)-1)
                if len(found)>2 and not drawn and len(self.read_tables)<80:
                    self.read_tables.append({'caption':caption[:200],'heading':' – '.join(text for level,text in sorted(self.headings.items()) if level>1 and text)[:240],'rows':[(name,cells) for name,cells,_ in found]})
    def handle_data(self,data):
        if self.extra:return
        if self.ld is not None:self.ld.append(data);return
        if self.math is not None:
            if self.math['take']:self.math['tex'].append(data)
            else:self.math['open'][-1][1].append(data)
            return
        if self.title:self.title_parts.append(data)
        elif self.skip:return
        elif self.tables:
            table=self.tables[-1]
            if self.caption:table['caption'].append(data)
            elif table['cell'] is not None:table['cell'].append(data)
        else:self.parts.append(data)
    def add_image(self,path,alt):
        if not path or len(self.images)>=16:return
        try:url=canonical_url(urljoin(self.url,path))
        except (ValueError,ResearchError):return
        if url not in {r['url'] for r in self.images}:self.images.append({'url':url,'alt':str(alt)[:300],'sourceUrl':self.url,'license':'Not established; inspect the source before reuse.'})


def pdf_text(body,max_pages=40):
    """Text and tables of a PDF (brochures, spec sheets, official reports), page by page, with PyMuPDF."""
    import pymupdf as fitz
    lines=[];tables=0
    with fitz.open(stream=body,filetype='pdf') as document:
        title=(document.metadata or {}).get('title','')
        for number,page in enumerate(document,1):
            if number>max_pages:break
            lines.append(f'[Page {number}]')
            try:
                found=page.find_tables()
                for table in found.tables[:8]:
                    rows=[[re.sub(r'\s+',' ',str(cell or '')).strip() for cell in row] for row in table.extract()]
                    header=getattr(table,'header',None)  # PyMuPDF says whether the first row is the column header
                    lines+=table_lines(rows,head=bool(header is not None and not getattr(header,'external',True)));tables+=1
            except Exception:pass
            lines.append(page.get_text('text'))
    return '\n'.join(lines),title,tables


def markdown_text(raw):
    """(title, day, text) of a page a site sent as Markdown: the file's head is left out, links keep their words, pictures go."""
    raw=raw.replace('\r\n','\n').lstrip('\ufeff');head=re.match(r'---\n(.*?)\n---\n',raw,re.S);fields={}
    if head:
        raw=raw[head.end():];fields={key.casefold():value.strip().strip('"\'') for key,value in re.findall(r'^(\w+):[ \t]*(.+)$',head.group(1),re.M)}
    heading=re.search(r'^#[ \t]+(.+)$',raw,re.M)
    day=re.match(r'(?:19|20)\d\d-\d\d-\d\d',fields.get('date') or fields.get('updated') or fields.get('lastmod') or '')
    text=re.sub(r'!\[[^\]\n]*\]\([^)\n]*\)','',raw);text=re.sub(r'(?<!!)\[([^\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)',r'\1',text)
    return fields.get('title') or (heading.group(1).strip() if heading else ''),day.group(0) if day else '',text


def extract_page(result,most=150_000):
    """The readable text of a fetched page, at most `most` characters (a link the user gave may be a long standard or manual)."""
    content_type=result['headers'].get('content-type','').lower()
    method='text'
    if 'application/pdf' in content_type or result['body'][:5]==b'%PDF-':
        try:text,pdf_title,tables=pdf_text(result['body'])
        except Exception as exc:raise ResearchError('The PDF could not be read: '+str(exc)[:120])
        text=re.sub(r'[^\S\n]+',' ',text);text=re.sub(r'\n\s*\n+','\n',text).strip()[:most]
        if len(text)<80:raise ResearchError('The PDF has no readable text (it may be scanned images).')
        return {'url':result['url'],'canonicalUrl':result['url'],'title':(pdf_title or urlsplit(result['url']).path.rsplit('/',1)[-1] or urlsplit(result['url']).hostname)[:240],
                'domain':urlsplit(result['url']).hostname,'published':'','retrievedAt':time.time(),'text':text,'contentFingerprint':hashlib.sha256(text.encode()).hexdigest(),
                'responseFingerprint':result['sha256'],'fetchStatus':'FETCHED','sourceType':'pdf','images':[],'extraction':{'method':'pdf','tables':tables,'structured':0}}
    # Documentation sites send Markdown to readers that take plain text (docs.docker.com was refused whole, 2026-12-04).
    if not any(kind in content_type for kind in ['html','text/plain','text/markdown','text/x-markdown','application/json']):raise ResearchError('This source is not a supported text page.')
    raw=result['body'].decode('utf-8','replace');parser=PageExtractor(result['url'])
    if 'html' in content_type:
        parser.feed(raw);parser.close();method='html'
        over=sum(map(len,parser.parts))+400-most
        for index in sorted(parser.long_tables,key=lambda index:-len(parser.parts[index])):  # a table of 495 combinations pushed every match of a World Cup off the page (2026-12-05)
            if over<=0:break
            rows=parser.parts[index].split('\n');size=max(12_000,len(parser.parts[index])-over);head=tail=0
            while head<len(rows) and sum(map(len,rows[:head+1]))<.7*size:head+=1
            while tail<len(rows)-head and sum(map(len,rows[len(rows)-tail-1:]))<.3*size:tail+=1
            kept='\n'.join([*rows[:head],f'[{len(rows)-head-tail} rows of this table are left out]',*rows[len(rows)-tail:]]);over-=len(parser.parts[index])-len(kept);parser.parts[index]=kept
        # Product facts published as JSON-LD lead the page text (they name the exact model and its offer price).
        text='\n'.join(parser.ld_lines)+'\n'+joined(parser.parts)
    elif 'json' in content_type:
        try:text=json.dumps(json.loads(raw),ensure_ascii=False)
        except ValueError:raise ResearchError('The page returned malformed JSON.') from None
    elif 'markdown' in content_type:
        title,day,text=markdown_text(raw);parser.title_parts=[title];parser.published=parser.published or day;method='markdown'
    else:text=raw
    text=re.sub(r'[^\S\n]+',' ',text);text=re.sub(r'\n\s*\n+','\n',text).strip()[:most]
    if 'html' in content_type:text=re.sub(r'(?m)^ +| +$','',text)
    if len(text)<80:raise ResearchError('The page has insufficient readable content; it may require browser rendering.')
    title=' '.join(parser.title_parts).strip()[:240] or urlsplit(result['url']).hostname
    if re.search(r'(?:^|\.)wikipedia\.org$',urlsplit(result['url']).hostname or ''):title=re.sub(r'\s+[-–—]\s+Wikipedia$','',title)
    return {'url':result['url'],'canonicalUrl':parser.canonical,'title':title,'domain':urlsplit(result['url']).hostname,'published':parser.published,'retrievedAt':time.time(),'text':text,'contentFingerprint':hashlib.sha256(text.encode()).hexdigest(),'responseFingerprint':result['sha256'],'fetchStatus':'FETCHED','sourceType':'webpage','images':parser.images,'tables':parser.read_tables,'extraction':{'method':method,'tables':parser.table_count,'structured':len(parser.ld_lines)}}


class PageCache:
    """Pages read in this session, in memory only (nothing about the user's searches is written to disk for it).

    A page keeps the time it was really read. The caller gives the age it accepts: short for questions about current things."""
    def __init__(self,most=40):self.most=most;self._rows={};self._lock=threading.Lock()
    def get(self,url,seconds):
        with self._lock:page=self._rows.get(url)
        if page is None or not 0<=time.time()-page['retrievedAt']<=seconds:return None
        return dict(page,fromCache=True)
    def put(self,url,page):
        if not page.get('retrievedAt'):return
        with self._lock:
            self._rows.pop(url,None);self._rows[url]=dict(page)
            while len(self._rows)>self.most:self._rows.pop(next(iter(self._rows)))
    def clear(self):
        with self._lock:self._rows.clear()


PAGES=PageCache()


_DDG_PAUSED_UNTIL=[0.0]
_FIXED_ZONES={'Asia/Kolkata':330,'Asia/Calcutta':330,'Asia/Colombo':330,'Asia/Kathmandu':345,'Asia/Dhaka':360,'Asia/Karachi':300,'Asia/Dubai':240,
              'Asia/Muscat':240,'Asia/Riyadh':180,'Asia/Qatar':180,'Asia/Kuwait':180,'Asia/Bahrain':180,'Asia/Baghdad':180,'Asia/Kabul':270,'Asia/Tashkent':300,
              'Asia/Yangon':390,'Asia/Bangkok':420,'Asia/Ho_Chi_Minh':420,'Asia/Jakarta':420,'Asia/Singapore':480,'Asia/Kuala_Lumpur':480,'Asia/Shanghai':480,
              'Asia/Hong_Kong':480,'Asia/Taipei':480,'Asia/Manila':480,'Asia/Tokyo':540,'Asia/Seoul':540,'Africa/Nairobi':180,'Africa/Lagos':60,
              'Africa/Johannesburg':120,'Africa/Cairo':120,'Europe/Moscow':180,'Europe/Istanbul':180,'America/Sao_Paulo':-180,'UTC':0}


# Questions whose answer changes over time also get a news search in the 'web' composite.
FRESH=re.compile(r'\b(?:latest|news|today|tonight|right now|nowadays|these days|as of now|yesterday|tomorrow|this (?:week|month|year)|current(?:ly)?|recent(?:ly)?|update[sd]?|price[sd]?|cost|rate|score|won|wins?|winner|results?|election|launch(?:ed|es)?|released?|announced?|stock|weather|match|20(?:2[4-9]|[3-9]\d))\b',re.I)

_INFOBOX_SKIP={'name','logo','logo_size','image','image_size','alt','caption','colors','colours','website','hac','type','module','embed','signature','map','pushpin_map','coordinates'}
_UNITS={'in':'inches','mm':'mm','cm':'cm','g':'g','kg':'kg','oz':'oz','lb':'lb','km':'km','mi':'miles','m':'m','ft':'ft','km2':'km2','sqmi':'sq mi','kmh':'km/h','mph':'mph'}
_LIST_TEMPLATES={'ubl','unbulleted list','plainlist','flatlist','hlist','nowrap','nobr','small','br separated entries','bulleted list','enum','abbr','lang'}


def _template(match):
    parts=[part.strip() for part in match.group(1).split('|')];name=parts[0].casefold().strip()
    args=[part for part in parts[1:] if '=' not in part.split(' ')[0] and not re.match(r'^\w+\s*=',part)]
    if name=='convert' and len(args)>=2:return f"{args[0].replace('xx',' x ')} {_UNITS.get(args[1],args[1])}"
    if name in {'nbsp','spaces'}:return ' '
    if name in {'br','-'}:return '; '
    if name.startswith(('start date','end date','birth date','death date','film date')):return '-'.join(arg for arg in args[:3] if arg.isdigit())
    if name in _LIST_TEMPLATES or name.startswith('plainlist'):return '; '.join(arg.lstrip('* ').strip() for arg in args if arg.strip())
    if name in {'resx'} and len(args)>=2:return f'{args[0]}x{args[1]}'
    if name in {'f/'}:return 'f/'
    if name in {'us$','usd'} and args:return 'US$'+args[0]
    if name in {'inrconvert','inr'} and args:return '₹'+args[0]
    return ''


def infobox_text(wikitext,limit=3600):
    """'Key: value' lines from the first {{Infobox ...}} of a Wikipedia article's lead wikitext.

    Plain-text extracts drop the infobox, where Wikipedia keeps a product's battery, weight, display and dates."""
    text=str(wikitext or '');start=re.search(r'\{\{\s*infobox',text,re.I)
    if not start:return ''
    depth=0;end=None;index=start.start()
    while index<len(text)-1:
        pair=text[index:index+2]
        if pair=='{{':depth+=1;index+=2;continue
        if pair=='}}':
            depth-=1;index+=2
            if depth==0:end=index;break
            continue
        index+=1
    if end is None:return ''
    body=text[start.start()+2:end-2]
    body=re.sub(r'<ref[^>/]*/>|<ref[^>]*>.*?</ref>','',body,flags=re.S|re.I)
    body=re.sub(r'<!--.*?-->','',body,flags=re.S)
    body=re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]',r'\1',body)
    body=re.sub(r'\[https?://\S+\s+([^\]]*)\]',r'\1',body)
    for _ in range(8):
        body,count=re.subn(r'\{\{([^{}]*)\}\}',_template,body)
        if not count:break
    body=re.sub(r'<br\s*/?>',';',body,flags=re.I);body=re.sub(r'<[^>]+>','',body)
    body=body.replace("'''",'').replace("''",'').replace('&nbsp;',' ')
    lines=[]
    for param in re.split(r'\n\s*\|',body)[1:]:
        key,_,value=param.partition('=');key=key.strip().casefold()
        value=re.sub(r'\s*;\s*(?:;\s*)*','; ',re.sub(r'\s+',' ',value)).strip(' ;|')
        if not value or key in _INFOBOX_SKIP or not re.match(r'^[a-z][a-z0-9_ ]*$',key):continue
        if key in {'display','screen'}:  # a screen diagonal in mm ("160 mm FHD+") also in inches, the unit people compare
            value=re.sub(r'(?<![\d.x×])(\d{2,3}(?:\.\d)?)\s?mm\b(?!\s*[x×])',lambda m:f'{float(m.group(1))/25.4:.1f} in ({m.group(1)} mm)' if 50<=float(m.group(1))<=400 else m.group(0),value)
        lines.append(f"{key.replace('_',' ').capitalize()}: {value[:300]}.")
    return '\n'.join(lines)[:limit]


LOCAL_SEARCH_HOST,LOCAL_SEARCH_PORT='127.0.0.1',8888
LOCAL_SEARCH_DISTRO='OfflineStudio-Search'
_LOCAL_SEARCH={'ok':None,'checked':0.0}
_LOCAL_SEARCH_LOCK=threading.Lock()


def _local_get(path,timeout=4):
    # The one local service research may reach: the fixed address of Offline Studio's own SearXNG, never a URL taken
    # from settings or a page, so the private-network guard above stays closed for everything else.
    connection=http.client.HTTPConnection(LOCAL_SEARCH_HOST,LOCAL_SEARCH_PORT,timeout=timeout)
    try:
        connection.request('GET',path,headers={'Accept':'application/json','User-Agent':SafeWebClient.USER_AGENT})
        response=connection.getresponse();body=response.read(3_000_001)
        if len(body)>3_000_000:raise ResearchError('Local search answer exceeds the byte limit.')
        return response.status,body
    finally:connection.close()


def local_search_available(start=True,runner=None):
    """True when Offline Studio's own SearXNG (WSL distro OfflineStudio-Search) answers, starting it once if needed.

    Owner 2026-11-14: a free, unlimited search engine instead of DuckDuckGo, which asks this PC for a human check.
    A failed start is remembered for five minutes so a missing engine never slows every question."""
    with _LOCAL_SEARCH_LOCK:
        now=time.monotonic()
        if _LOCAL_SEARCH['ok'] is False and now-_LOCAL_SEARCH['checked']<300:return False
        try:
            if _local_get('/healthz',2)[0]==200:
                _LOCAL_SEARCH.update(ok=True,checked=now);return True
        except (OSError,http.client.HTTPException,ResearchError):pass
        if not start or os.name!='nt':
            _LOCAL_SEARCH.update(ok=False,checked=now);return False
        ok=False
        try:
            # Measured 2026-11-15: WSL stopped the distro soon after the starting command returned, so SearXNG died
            # between questions and each search fell back to DuckDuckGo (10 s timeouts, 30-50 s searches). The
            # starting wsl.exe now stays open, sleeping, which keeps the engine up; it ends itself after 30 minutes
            # and is started again by the next search after that.
            keeper=(runner or subprocess.Popen)(['wsl.exe','-d',LOCAL_SEARCH_DISTRO,'-u','root','--','bash','-c','bash /opt/searxng/run.sh && exec sleep 1800'],
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            _LOCAL_SEARCH['keeper']=keeper;end=time.monotonic()+30
            while time.monotonic()<end:
                try:
                    if _local_get('/healthz',2)[0]==200:ok=True;break
                except (OSError,http.client.HTTPException,ResearchError):pass
                if keeper.poll() is not None:break  # the start script failed
                time.sleep(.5)
            if not ok and keeper.poll() is None:
                # Startup timed out: do not leave wsl.exe sleeping for 30 minutes (review BUG-048).
                try:keeper.terminate()
                except OSError:pass
                _LOCAL_SEARCH.pop('keeper',None)
        except (OSError,subprocess.SubprocessError):ok=False
        _LOCAL_SEARCH.update(ok=ok,checked=time.monotonic());return ok


def warm_local_search():
    """Start the local search engine in the background so the first web question does not wait for it."""
    if os.name=='nt':threading.Thread(target=local_search_available,daemon=True,name='search-warmup').start()


COMPOSITE={'web','brave','searxng'}  # providers searched together with encyclopedia and news
WIKI_COOLDOWN_SECONDS=60
WIKI_GAP_SECONDS=(.3,1.0)  # least time between the starts of two requests to Wikipedia: normally, and in the minutes after it refused one
_WIKI_LAST=[0.0,0.0]  # last start, time until which the longer gap is kept
_WIKI_COOLDOWN=[0.0]  # monotonic time until which Wikipedia's API is not asked again after it kept refusing


class SearchProviders:
    """Documented search APIs through the same bounded public network client.

    ``public`` combines no-key encyclopedia/scholarly discovery within one query
    budget. It is explicitly not internet-wide search. Image discovery uses
    Commons metadata; a search result does not imply the image was downloaded.
    """
    CAPABILITIES={
        'none':{'breadth':'direct URLs only','web':False,'images':False,'keyRequired':False},
        'web':{'breadth':'Internet-wide results (DuckDuckGo Lite) + Bing News for current events + Wikipedia; no key; pages read under robots rules','web':True,'images':True,'keyRequired':False},
        'public':{'breadth':'Wikipedia encyclopedia + Crossref scholarly metadata; not internet-wide','web':True,'images':True,'keyRequired':False},
        'wikimedia':{'breadth':'Wikipedia encyclopedia; not internet-wide','web':True,'images':True,'keyRequired':False},
        'wikipedia':{'breadth':'Wikipedia encyclopedia; not internet-wide','web':True,'images':True,'keyRequired':False},
        'commons':{'breadth':'Wikimedia Commons media metadata; not general web search','web':False,'images':True,'keyRequired':False},
        'crossref':{'breadth':'Crossref scholarly metadata; not full publisher text or internet-wide','web':True,'images':False,'keyRequired':False},
        'searxng':{'breadth':'Configured SearXNG instance and its enabled engines','web':True,'images':True,'keyRequired':False},
        'brave':{'breadth':'Brave internet-wide search API; user-controlled subscription/quota','web':True,'images':True,'keyRequired':True},
    }
    def __init__(self,client,settings,secret=''):
        self.client=client;self.settings=settings;self.secret=secret;self.query_count=0;self.reference_query_count=0;self.last_meta={};self.responses=[];self._budget_lock=threading.Lock();self._found={}
        self.trace=[]  # seconds and result count per engine search, kept with the research run
        self.query_budget=max(1,min(4,int(settings.get('research_max_queries',2))));self.reference_budget=1
        # One query to each of the composite's engines (web results, news, encyclopedia).
        if settings.get('research_provider') in COMPOSITE:self.query_budget=max(self.query_budget,3)
    @classmethod
    def capabilities(cls,provider):
        return dict(cls.CAPABILITIES.get(provider,cls.CAPABILITIES['none']))
    @staticmethod
    def plain(value,limit=1000):
        parser=PageExtractor('https://en.wikipedia.org/');parser.feed(str(value or '')[:max(1000,limit*3)])
        return re.sub(r'\s+',' ',joined(parser.parts)).strip()[:limit]
    @staticmethod
    def checked_url(value):
        url=canonical_url(value)
        try:address=ipaddress.ip_address(urlsplit(url).hostname)
        except ValueError:return url
        if not address_is_public(address):raise ResearchError('Private/reserved result URL rejected.')
        return url
    _WIKI_LOCK=threading.Lock()
    def _json(self,url,headers=None,limit=750_000):
        # Explicit API endpoints are requested as APIs, not crawled HTML. They
        # retain the identical destination/TLS/redirect/byte/time boundary.
        if urlsplit(url).hostname=='en.wikipedia.org':
            # Real app 20261114y: parallel reads got HTTP 429 for every article, and the model invented the phone specs.
            # Wikipedia asks API clients to send requests one at a time; a refusal is retried once after a pause.
            # Real app 20261114z: one retry after 2.5 s was refused again; two retries back off 3 s, then 6 s.
            # Real app 20261115f: those pauses ran while holding the lock every other Wikipedia call waits on, so one
            # refusal made searches take 12-32 s each. Now one retry after 1 s; if Wikipedia still refuses, it is
            # skipped for a minute (the web search engine still answers) instead of being waited on.
            if time.monotonic()<_WIKI_COOLDOWN[0]:raise ResearchError('Wikipedia is limiting requests; skipped for now (HTTP 429).')
            with self._WIKI_LOCK:
                for pause in (1,None):
                    if time.monotonic()<_WIKI_COOLDOWN[0]:raise ResearchError('Wikipedia is limiting requests; skipped for now (HTTP 429).')
                    now=time.monotonic();gap=_WIKI_LAST[0]+WIKI_GAP_SECONDS[now<_WIKI_LAST[1]]-now
                    if gap>0:time.sleep(min(gap,WIKI_GAP_SECONDS[1]));self.client.check()
                    _WIKI_LAST[0]=time.monotonic()
                    try:response=self.client.fetch(url,headers=headers,robots=False,limit=limit);break
                    except ResearchError as exc:
                        if 'HTTP 429' not in str(exc):raise
                        _WIKI_LAST[1]=time.monotonic()+300
                        if pause is None:_WIKI_COOLDOWN[0]=time.monotonic()+WIKI_COOLDOWN_SECONDS;raise
                        time.sleep(pause);self.client.check()
        else:response=self.client.fetch(url,headers=headers,robots=False,limit=limit)
        if 'json' not in response.get('headers',{}).get('content-type','').lower():raise ResearchError('Provider did not return JSON. For SearXNG, enable JSON output on the selected instance.')
        try:data=json.loads(response['body'])
        except (ValueError,TypeError):raise ResearchError('Provider returned malformed JSON.') from None
        if not isinstance(data,dict):raise ResearchError('Provider JSON schema was not an object.')
        if data.get('error'):raise ResearchError('Provider reported an API error; check configuration, query, quota and credentials.')
        self.responses.append({'url':response['url'],'responseFingerprint':response['sha256'],'bytes':len(response['body']),'retrievedAt':time.time()})
        return data,response
    def _query(self,url,headers=None,reference=False):
        if reference:
            with self._budget_lock:
                if self.reference_query_count>=self.reference_budget:raise ResearchError('Configured visual reference query budget exhausted.')
                self.client.check();self.reference_query_count+=1
        else:
            with self._budget_lock:  # searches run in parallel threads (2026-11-14)
                if self.query_count>=self.query_budget:raise ResearchError('Configured discovery query budget exhausted.')
                self.client.check();self.query_count+=1
        return self._json(url,headers)
    def search(self,query,images=False,page=1,limit=8,engines=None):
        self.client.check();provider=self.settings.get('research_provider','none');query=str(query).strip()[:400]
        if not query:raise ResearchError('Enter a nonempty discovery query.')
        page=max(1,min(5,int(page)));limit=max(1,min(20,int(limit)));started=time.monotonic();before=self.query_count;before_ref=self.reference_query_count;before_responses=len(self.responses)
        if provider not in self.CAPABILITIES or provider=='none':raise ResearchError('No search provider configured. Choose Public discovery (encyclopedia/scholarly), configure SearXNG/Brave, or include public URLs.')
        rows=[];errors=[];groups=[]
        if provider in {'public'}|COMPOSITE and not images:
            # Encyclopedia before news: searches run in parallel against a small budget, and real app 20261114u spent the
            # last query on a second news search, so the DPDP Act article was never searched (answer: invented penalties).
            # A configured Brave key or SearXNG instance takes DuckDuckGo's place in every search plan, keeping the
            # per-item encyclopedia and news searches (owner 2026-11-14: DuckDuckGo asks this PC for a human check).
            primary=provider if provider in {'brave','searxng'} else 'local' if provider=='web' and local_search_available() else 'ddg'
            sources=['wikimedia','crossref'] if provider=='public' else [primary if e=='ddg' else e for e in (engines or ['ddg','wikimedia']+(['bingnews'] if FRESH.search(query) else []))]
            sources=list(dict.fromkeys(sources))
            if provider=='brave' and not self.secret:raise ResearchError('Brave Search is selected, but its API key is not configured.')
            primary_rows=None
            # The engines of one search run at the same time (2026-11-15: one after another they took 3 s a search);
            # their results keep the plan's order.
            def one(source):
                begun=time.monotonic()
                try:found=self._once(source,query,page,limit)
                except (InterruptedError,PermissionError) as exc:return None,exc
                except Exception as exc:
                    self.trace.append({'source':source,'query':query[:80],'seconds':round(time.monotonic()-begun,2),'error':str(exc)[:120]});return None,exc
                self.trace.append({'source':source,'query':query[:80],'seconds':round(time.monotonic()-begun,2),'rows':len(found)});return found,None
            live=sources if self.query_count<self.query_budget else []
            if live:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=len(live),thread_name_prefix='search-engine') as pool:outcomes=list(pool.map(one,live))
            else:outcomes=[]
            for source,(found,exc) in zip(live,outcomes):
                if isinstance(exc,(InterruptedError,PermissionError)):raise exc
                if exc is not None:errors.append(source+': '+str(exc)[:240]);continue
                groups.append(found)
                if source==primary:primary_rows=len(found)
            # Web results blocked (human check): current news still answers most open questions.
            if provider!='public' and primary in sources and 'bingnews' not in sources and (primary_rows==0 or any(e.startswith(primary+':') for e in errors)):
                try:groups.insert(0,self._once('bingnews',query,page,limit))
                except (InterruptedError,PermissionError):raise
                except Exception as exc:errors.append('bingnews: '+str(exc)[:240])
            rows=[group[index] for index in range(limit) for group in groups if index<len(group)]
            if not rows and errors:raise ResearchError('; '.join(errors))
        else:rows=self._search(provider,query,images,page,limit)
        unique={}
        for row in rows:
            key=row.get('imageUrl') if images else row['url']
            if key and key not in unique:unique[key]=row
        # Public composite keeps some results from each successful domain.
        result=list(unique.values())[:limit*2 if provider in {'public'}|COMPOSITE and not images else limit]
        self.last_meta={'provider':provider,'breadth':self.capabilities(provider)['breadth'],'images':bool(images),'page':page,'resultsCount':len(result),'queriesSent':(self.query_count-before)+(self.reference_query_count-before_ref),'totalQueriesSent':self.query_count,'totalReferenceQueriesSent':self.reference_query_count,'latencyMs':round((time.monotonic()-started)*1000,2),'errors':errors,'nextPage':page+1 if result and page<5 else None,'responseEvidence':self.responses[before_responses:]}
        return result
    def _once(self,provider,query,page,limit):
        # The same engine and words once per run: a DuckDuckGo human check fell back to the news search that a
        # parallel search also ran, spending the query budget twice on identical results (real app 20261114u).
        key=(provider,query.casefold(),page,limit)
        with self._budget_lock:found=self._found.get(key)
        if found is None:
            found=self._search(provider,query,False,page,limit)
            with self._budget_lock:found=self._found.setdefault(key,found)
        return list(found)
    def _search(self,provider,query,images,page,limit):
        if images and provider in {'public','web','wikimedia','wikipedia','commons'}:return self._commons(query,page,limit,reference=True)
        if provider=='ddg':return self._duckduckgo(query,limit)
        if provider=='local':return self._local(query,page,limit)
        if provider=='bingnews':return self._bing_news(query,limit)
        if provider=='weather':return self._weather(query,limit)
        if provider=='fx':return self._fx(query)
        offset=(page-1)*limit
        if provider=='searxng':
            endpoint=canonical_url(self.settings.get('research_endpoint',''));data,_=self._query(endpoint+('&' if '?' in endpoint else '?')+urlencode({'q':query,'format':'json','categories':'images' if images else 'general','pageno':page}))
            if not isinstance(data.get('results'),list):raise ResearchError('SearXNG JSON has no results array; JSON search may be disabled.')
            return self._normalize(data['results'],provider,images,limit)
        if provider=='brave':
            if not self.secret:raise ResearchError('Brave Search is selected, but its API key is not configured.')
            endpoint='https://api.search.brave.com/res/v1/'+('images' if images else 'web')+'/search?'+urlencode({'q':query,'count':limit,'offset':page-1})
            data,_=self._query(endpoint,{'X-Subscription-Token':self.secret,'Accept':'application/json'})
            web=data.get('web') or {}
            if not isinstance(web,dict):raise ResearchError('Brave response has an unexpected web schema.')
            rows=data.get('results',[]) if images else web.get('results',[])
            if not isinstance(rows,list):raise ResearchError('Brave response has an unexpected result schema.')
            return self._normalize(rows,provider,images,limit)
        if provider in {'wikimedia','wikipedia'}:
            params={'action':'query','list':'search','srsearch':query,'srlimit':limit,'sroffset':offset,'format':'json','formatversion':2,'maxlag':5}
            data,_=self._query('https://en.wikipedia.org/w/api.php?'+urlencode(params));rows=data.get('query',{}).get('search',[])
            if not isinstance(rows,list):raise ResearchError('Wikipedia response has no search array.')
            result=[]
            for row in rows[:limit]:
                try:
                    ident=int(row['pageid']);title=self.plain(row['title'],240)
                    if ident<=0:continue
                    result.append(dict(self.result('https://en.wikipedia.org/wiki/'+quote(title.replace(' ','_'),safe=''),title,self.plain(row.get('snippet',''))),provider='wikimedia',metadataId=str(ident),published=str(row.get('timestamp',''))[:100],scope='encyclopedia article discovery'))
                except (KeyError,ValueError,TypeError,ResearchError):continue
            return result
        if provider=='crossref':
            if images:raise ResearchError('Crossref offers scholarly metadata, not image discovery.')
            data,_=self._query('https://api.crossref.org/works?'+urlencode({'query':query,'rows':limit,'offset':offset}));rows=data.get('message',{}).get('items',[])
            if not isinstance(rows,list):raise ResearchError('Crossref response has no work items array.')
            result=[]
            for row in rows[:limit]:
                doi=str(row.get('DOI',''))
                if not doi or len(doi)>300:continue
                title=(row.get('title') or ['Untitled scholarly work'])[0]
                try:result.append(dict(self.result('https://doi.org/'+quote(doi,safe='/'),self.plain(title,240),self.plain(row.get('abstract',''))),provider='crossref',metadataId=doi,published=self._crossref_date(row),scope='scholarly metadata; publisher full text not read'))
                except (ValueError,ResearchError):continue
            return result
        if provider=='commons':return self._commons(query,page,limit)
        raise ResearchError('Unsupported discovery provider.')
    def _page(self,url):
        # Keyless HTML/RSS endpoints are read like pages: robots rules apply and the query budget counts them.
        with self._budget_lock:
            if self.query_count>=self.query_budget:raise ResearchError('Configured discovery query budget exhausted.')
            self.client.check();self.query_count+=1
        response=self.client.fetch(url,limit=600_000)
        self.responses.append({'url':response['url'],'responseFingerprint':response['sha256'],'bytes':len(response['body']),'retrievedAt':time.time()})
        return response['body'].decode('utf-8','replace'),response
    def _duckduckgo(self,query,limit):
        # After a human check, stay away for 15 minutes instead of repeating automated queries.
        if time.time()<_DDG_PAUSED_UNTIL[0]:raise ResearchError('DuckDuckGo paused after a human check; other sources used.')
        try:body,response=self._page('https://lite.duckduckgo.com/lite/?'+urlencode({'q':query,'kl':'wt-wt'}))
        except (TimeoutError,OSError) as exc:
            # A request left hanging is how DuckDuckGo often refuses this PC: each one cost the full request timeout
            # (real app 20261115f: Bing News results every 10.5 s). Pause it like a human check, for 5 minutes.
            _DDG_PAUSED_UNTIL[0]=time.time()+300;raise ResearchError('DuckDuckGo did not answer; other sources used.') from exc
        # A human check is reported, never worked around.
        if response.get('status')!=200 or re.search(r'anomaly|captcha',body[:20000],re.I) and 'result-link' not in body:
            _DDG_PAUSED_UNTIL[0]=time.time()+900;raise ResearchError('DuckDuckGo asked for a human check; web results skipped.')
        result=[];snippets=re.findall(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>",body,re.S)
        links=re.findall(r"<a[^>]*href=['\"]([^'\"]+)['\"][^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>",body,re.S)
        for index,(href,title) in enumerate(links):
            href=html.unescape(href);target=parse_qs(urlsplit(href).query).get('uddg',[''])[0] if '/l/?' in href else href
            if not target.startswith(('http://','https://')):continue
            host=(urlsplit(target).hostname or '').lower()
            if host.endswith('duckduckgo.com') or 'ad_domain=' in target:continue
            try:result.append(dict(self.result(target,self.plain(title,240),self.plain(snippets[index] if index<len(snippets) else '')),provider='duckduckgo',scope='web search result; page read separately'))
            except (ValueError,ResearchError):continue
            if len(result)>=limit:break
        return result
    def current_weather(self, place):
        """Reuse the bounded weather provider without a general search query."""
        self.client.check()
        return self.fetch_result(self._weather(place, 1)[0])

    def _weather(self,place,limit):
        """Live forecast as a citable source: Open-Meteo geocoding, then MET Norway's forecast API.

        Measured 2026-11-08: news pages carry no live weather, so "weather in Pune today" got a refusal.
        Both endpoints allow automated access under robots rules; Open-Meteo's forecast endpoint does not.
        """
        body,_=self._page('https://geocoding-api.open-meteo.com/v1/search?'+urlencode({'name':place,'count':1,'language':'en','format':'json'}))
        try:hit=(json.loads(body).get('results') or [])[0]
        except (ValueError,IndexError,AttributeError):raise ResearchError('No place found for the weather question.') from None
        lat=round(float(hit['latitude']),3);lon=round(float(hit['longitude']),3)
        name=', '.join(str(part) for part in [hit.get('name'),hit.get('admin1'),hit.get('country')] if part)
        url=f'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat}&lon={lon}'
        url=self.checked_url(url)
        return [dict(url=url,title='Weather forecast for '+name+' (MET Norway)',snippet='Live forecast data for '+name+'.',provider='weather',
                     metadataId=json.dumps({'lat':lat,'lon':lon,'name':name,'timezone':hit.get('timezone','')}),scope='live weather forecast API')]
    def _fx(self,query):
        """Exchange rate as a citable source: "USD INR 250" -> the Frankfurter API (ECB reference rates, no key).

        Battery 2026-11-14: "convert 250 US dollars to rupees at today's rate" searched "Convert 250", read a
        file-converter page and an armoured-vehicle article, and the earlier answer used a made-up 83.50."""
        parts=str(query).split()
        if len(parts)<2 or not all(re.fullmatch(r'[A-Z]{3}',p) for p in parts[:2]):raise ResearchError('Exchange-rate query needs two currency codes.')
        amount=parts[2] if len(parts)>2 and re.fullmatch(r'\d+(?:\.\d+)?',parts[2]) else '1'
        url=self.checked_url('https://api.frankfurter.dev/v1/latest?'+urlencode({'base':parts[0],'symbols':parts[1]}))
        return [dict(url=url,title=f'{parts[0]} to {parts[1]} exchange rate (ECB reference rate via Frankfurter)',snippet='Latest published reference rate.',
                     provider='fx',metadataId=json.dumps({'base':parts[0],'target':parts[1],'amount':amount}),scope='live exchange-rate API')]
    def _fx_page(self,row):
        meta=json.loads(row.get('metadataId') or '{}')
        body,response=self._page(row['url'])
        try:
            data=json.loads(body);rate=float(data['rates'][meta['target']]);day=str(data.get('date',''))
        except (ValueError,KeyError,TypeError):raise ResearchError('Exchange-rate service returned no rate.') from None
        amount=float(meta.get('amount') or 1)
        lines=[f"1 {meta['base']} = {rate:g} {meta['target']} (European Central Bank reference rate published {day}; banks and cards charge a margin on top).",
               f"1 {meta['target']} = {1/rate:.6g} {meta['base']}."]
        if amount!=1:lines.insert(1,f"{amount:g} {meta['base']} = {amount*rate:,.2f} {meta['target']} at this rate.")
        lines.append('Reference rates are published on working days around 16:00 CET; this is not a live trading quote.')
        return self._api_evidence(row['url'],row['title'],chr(10).join(lines),response,'exchange_rate',published=day,
                                  coverage='ECB euro foreign exchange reference rates, served by the Frankfurter API.',license='ECB reference rates (public).')
    def _weather_page(self,row):
        meta=json.loads(row.get('metadataId') or '{}')
        body,response=self._page(row['url'])
        try:series=json.loads(body)['properties']['timeseries']
        except (ValueError,KeyError,TypeError):raise ResearchError('Weather service returned no forecast.') from None
        if not series:raise ResearchError('Weather service returned no forecast.')
        from datetime import datetime,timedelta,timezone as _tz
        try:
            from zoneinfo import ZoneInfo;zone=ZoneInfo(meta.get('timezone') or 'UTC')
        except Exception:
            # This Python has no tz database; zones without daylight saving are exact from a fixed offset.
            minutes=_FIXED_ZONES.get(meta.get('timezone',''))
            zone=_tz(timedelta(minutes=minutes),'local') if minutes is not None else None
        def local(stamp):
            moment=datetime.fromisoformat(stamp.replace('Z','+00:00'))
            return moment.astimezone(zone).strftime('%a %d %b %H:%M') if zone else moment.strftime('%a %d %b %H:%M UTC')
        def describe(entry):
            data=entry.get('data',{});now=data.get('instant',{}).get('details',{})
            nxt=data.get('next_1_hours') or data.get('next_6_hours') or {}
            sky=re.sub(r'_(?:day|night|polartwilight)$','',str(nxt.get('summary',{}).get('symbol_code','')))
            sky=re.sub(r'(clear|partly|light|heavy|rain|sleet|snow)(?=[a-z])',r'\1 ',sky).replace('and thunder',' and thunder').strip()
            rain=nxt.get('details',{}).get('precipitation_amount')
            return (f"{now.get('air_temperature')} °C, {sky or 'conditions n/a'}, humidity {now.get('relative_humidity')}%, wind {now.get('wind_speed')} m/s"
                    +(f", rain {rain} mm" if rain is not None else ''))
        first=series[0];lines=[f"Weather for {meta.get('name','the place')} - forecast updated {local(first['time'])}.",'Now: '+describe(first)]
        day=[entry for entry in series[:25] if entry.get('data',{}).get('instant',{}).get('details',{}).get('air_temperature') is not None]
        temps=[entry['data']['instant']['details']['air_temperature'] for entry in day]
        if temps:lines.append(f'Next 24 hours: low {min(temps)} °C, high {max(temps)} °C.')
        for entry in series[3:25:3]:lines.append(local(entry['time'])+': '+describe(entry))
        lines.append('Data: MET Norway (CC BY 4.0); place lookup: Open-Meteo.')
        return self._api_evidence(row['url'],row['title'],'\n'.join(lines),response,'live_weather_forecast',published=first['time'],
                                  coverage='Point forecast from the MET Norway Locationforecast API.',license='MET Norway data, CC BY 4.0 (attribution: MET Norway).')
    def _local(self,query,page,limit):
        with self._budget_lock:
            if self.query_count>=self.query_budget:raise ResearchError('Configured discovery query budget exhausted.')
            self.client.check();self.query_count+=1
        params={'q':query,'format':'json','pageno':page,'categories':'general','language':'en-IN','timeout_limit':'3'}  # one engine that does not answer held every search for 6 s (2026-12-04)
        try:status,body=_local_get('/search?'+urlencode(params),20)
        except (OSError,http.client.HTTPException) as exc:raise ResearchError('Local search engine did not answer: '+str(exc)[:160])
        self.client.check()
        if status!=200:raise ResearchError('Local search engine returned HTTP '+str(status))
        try:data=json.loads(body.decode('utf-8'))
        except ValueError:raise ResearchError('Local search engine returned invalid JSON.')
        if not isinstance(data.get('results'),list):raise ResearchError('Local search engine returned no results array.')
        return self._normalize(data['results'],'searxng',False,limit)
    def _bing_news(self,query,limit):
        params={'q':query,'format':'rss'}
        # "Latest" questions want the newest articles, not the most relevant old ones (ISRO returned 2023 news).
        if re.search(r'\b(?:latest|news|today|recent(?:ly)?|this (?:week|month)|yesterday|now|current(?:ly)?)\b',query,re.I):params['qft']='sortbydate="1"'
        body,_=self._page('https://www.bing.com/news/search?'+urlencode(params))
        result=[]
        for item in re.findall(r'<item>(.*?)</item>',body,re.S)[:limit*2]:
            field=lambda name:html.unescape(re.sub(r'<!\[CDATA\[|\]\]>','',(re.search('<'+name+r'>(.*?)</'+name+'>',item,re.S) or [None,''])[1])).strip()
            link=field('link');target=parse_qs(urlsplit(link).query).get('url',[link])[0]
            if not target.startswith(('http://','https://')):continue
            try:result.append(dict(self.result(target,self.plain(field('title'),240),self.plain(field('description'))),provider='bingnews',published=field('pubDate')[:100],scope='news result; article read separately'))
            except (ValueError,ResearchError):continue
            if len(result)>=limit:break
        return result
    def _normalize(self,rows,provider,images,limit):
        result=[]
        for row in rows[:limit*3]:
            if not isinstance(row,dict):continue
            properties=row.get('properties') or {}
            if not isinstance(properties,dict):continue
            image=(row.get('img_src') or properties.get('url','')) if images else ''
            try:result.append(dict(self.result(row.get('url',''),self.plain(row.get('title',''),240),self.plain(row.get('content') or row.get('description','')),image),provider=provider,downloadUrl=self.checked_url(image) if image else '',scope='discovered result; target page not read'))
            except (ValueError,ResearchError):continue
        return result
    def _commons(self,query,page,limit,reference=False):
        # Literal phrase reduces unrelated lookalike vehicle matches. The UI
        # still requires a human to inspect the actual variant/reference.
        params={'action':'query','generator':'search','gsrsearch':'"'+query.replace('"','')+'"','gsrnamespace':6,'gsrlimit':limit,'gsroffset':(page-1)*limit,'prop':'imageinfo','iiprop':'url|size|mime|extmetadata','iiurlwidth':1000,'format':'json','formatversion':2,'maxlag':5}
        data,_=self._query('https://commons.wikimedia.org/w/api.php?'+urlencode(params),reference=reference);pages=data.get('query',{}).get('pages',[])
        if isinstance(pages,dict):pages=list(pages.values())
        if not isinstance(pages,list):raise ResearchError('Commons response has no page metadata array.')
        result=[]
        for row in sorted(pages,key=lambda r:r.get('index',999)):
            info=(row.get('imageinfo') or [{}])[0];mime=info.get('mime','')
            if mime not in {'image/jpeg','image/png','image/webp'}:continue
            metadata=info.get('extmetadata',{});value=lambda key:self.plain(metadata.get(key,{}).get('value',''),1000)
            try:
                source=self.checked_url(info['descriptionurl']);image=self.checked_url(info.get('thumburl') or info['url']);original=self.checked_url(info['url']);license_url=value('LicenseUrl')
                result.append(dict(self.result(source,self.plain(row.get('title',''),240),value('ImageDescription'),image),provider='commons',metadataId=str(int(row['pageid'])),sourceUrl=source,downloadUrl=image,originalImageUrl=original,alt=value('ImageDescription'),mime=mime,width=int(info.get('thumbwidth') or info.get('width') or 0),height=int(info.get('thumbheight') or info.get('height') or 0),originalWidth=int(info.get('width') or 0),originalHeight=int(info.get('height') or 0),license=value('LicenseShortName') or 'Not established',licenseUrl=self.checked_url(license_url) if license_url else '',artist=value('Artist'),credit=value('Credit'),attributionRequired=value('AttributionRequired').lower()=='true',restrictions=value('Restrictions'),published=value('DateTimeOriginal'),scope='Commons file metadata; image bytes not downloaded',status='DISCOVERED_NOT_DOWNLOADED'))
            except (KeyError,ValueError,TypeError,ResearchError):continue
        return result[:limit]
    @staticmethod
    def _crossref_date(row):
        parts=(row.get('published',{}).get('date-parts') or row.get('published-online',{}).get('date-parts') or [[]])[0]
        return '-'.join(str(value).zfill(4 if index==0 else 2) for index,value in enumerate(parts[:3]))
    def probe(self,query='Electric bicycle',images=False):
        started=time.monotonic()
        try:
            rows=self.search(query,images=images,limit=3)
            return dict(self.last_meta,status='AVAILABLE' if rows else 'RESPONDED_EMPTY',jsonCapable=True,connectionVerified=True,results=rows,verification='Actual API response parsed; page/image content acceptance is separate.')
        except (InterruptedError,PermissionError):raise
        except Exception as exc:return {'status':'UNAVAILABLE','provider':self.settings.get('research_provider','none'),'breadth':self.capabilities(self.settings.get('research_provider','none'))['breadth'],'connectionVerified':False,'jsonCapable':False,'error':str(exc)[:500],'latencyMs':round((time.monotonic()-started)*1000,2),'queriesSent':self.query_count}
    def fetch_result(self,row):
        """Read an actually discovered result using its documented public API.

        Wikipedia articles are read as pages, with their tables and formulas (the text of the programming interface has neither: the
        last four Summer Olympics were on the list that was found, and not in what was read, 2026-12-05); it remains the second way.
        Crossref returns metadata/abstract only. All other targets use the ordinary robots-enforcing page reader.
        """
        self.client.check();provider=row.get('provider')
        if provider=='weather':return self._weather_page(row)
        if provider=='fx':return self._fx_page(row)
        if provider=='wikimedia':
            ident=int(row.get('metadataId','0'))
            if ident<=0:raise ResearchError('Invalid discovered Wikipedia page identity.')
            try:
                page=extract_page(self.client.fetch(row['url']))
                if page['extraction']['method']=='html' and urlsplit(page['url']).hostname=='en.wikipedia.org':return dict(page,sourceType='encyclopedia_excerpt',provider='wikimedia')
            except ResearchError:self.client.check()  # too large, refused or busy: the interface below may still answer
            # Whole article plus the lead section's infobox (2026-11-14: 'exchars':1200 gave the model only the intro,
            # so the iPhone 16 / Pixel 9 articles yielded no battery, weight or price for a comparison).
            params={'action':'query','prop':'extracts|info|revisions|extlinks','pageids':ident,'explaintext':1,'inprop':'url','rvprop':'timestamp|ids|content','rvslots':'main','rvsection':0,'ellimit':30,'format':'json','formatversion':2,'maxlag':5}
            data,response=self._json('https://en.wikipedia.org/w/api.php?'+urlencode(params));pages=data.get('query',{}).get('pages',[])
            if not pages or pages[0].get('missing'):raise ResearchError('Discovered Wikipedia article no longer exists.')
            page=pages[0];text=str(page.get('extract','')).strip();url=self.checked_url(page.get('canonicalurl') or page.get('fullurl') or row['url'])
            if int(page.get('pageid',0))!=ident:raise ResearchError('Wikipedia page identity changed.')
            if urlsplit(url).hostname!='en.wikipedia.org':raise ResearchError('Wikipedia canonical host changed.')
            if len(text)<80:raise ResearchError('Discovered article has insufficient readable extract.')
            revisions=page.get('revisions') or [{}]
            facts=infobox_text(((revisions[0].get('slots') or {}).get('main') or {}).get('content',''))
            if facts:text='Key facts (Wikipedia infobox):\n'+facts+'\n\n'+text
            external=[]
            for link in page.get('extlinks',[])[:30]:
                try:external.append(self.checked_url(link.get('url') or link.get('*','')))
                except (ValueError,ResearchError):continue
            return self._api_evidence(url,page.get('title') or row.get('title',''),text,response,'encyclopedia_excerpt',published=revisions[0].get('timestamp',''),revisionId=revisions[0].get('revid'),externalLinks=list(dict.fromkeys(external)),coverage='Official TextExtracts excerpt, up to 1,200 characters; not a full-article archive.',license='Wikipedia content license applies; inspect the article history/attribution before reuse.')
        if provider=='crossref':
            doi=str(row.get('metadataId',''))
            if not doi or len(doi)>300:raise ResearchError('Invalid discovered DOI identity.')
            data,response=self._json('https://api.crossref.org/works/'+quote(doi,safe=''));work=data.get('message',{})
            if not isinstance(work,dict) or str(work.get('DOI','')).casefold()!=doi.casefold():raise ResearchError('Crossref work identity changed.')
            title=self.plain((work.get('title') or ['Untitled scholarly work'])[0],240);abstract=self.plain(work.get('abstract',''),12000);text=title+'\n'+abstract+'\nPublisher: '+self.plain(work.get('publisher',''),300)+'\nPublished: '+self._crossref_date(work)+'\nDOI: '+doi
            return self._api_evidence(self.checked_url('https://doi.org/'+quote(doi,safe='/')),title,text,response,'scholarly_metadata',published=self._crossref_date(work),coverage='Crossref deposited metadata and abstract, where present; publisher full text was not read.',license='Metadata does not imply publisher full-text/image reuse rights.')
        return extract_page(self.client.fetch(row['url']))
    @staticmethod
    def _api_evidence(url,title,text,response,source_type,**metadata):
        return dict(url=url,canonicalUrl=url,title=str(title)[:240],domain=urlsplit(url).hostname,retrievedAt=time.time(),text=text[:150000],contentFingerprint=hashlib.sha256(text.encode()).hexdigest(),responseFingerprint=response['sha256'],fetchStatus='FETCHED',sourceType=source_type,images=[],apiUrl=response['url'],**metadata)
    @staticmethod
    def result(url,title,snippet,image=''):
        return {'url':SearchProviders.checked_url(url),'title':str(title)[:240],'snippet':str(snippet)[:1000],'imageUrl':SearchProviders.checked_url(image) if image else '', 'status':'DISCOVERED_NOT_READ'}
