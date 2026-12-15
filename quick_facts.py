"""Small questions with one certain answer, worked out by the app so that the model need not think about them.

"Convert 72 km/h to metres per second" took 32.8 s because a number with a unit counted as a hard problem and was sent
to hidden thinking (measured 2026-12-16). Every pattern here covers the WHOLE message: a condition, a second number or
an unusual word means no match, and the message keeps its thinking. A wrong fact is worse than a slow answer.
"""
from __future__ import annotations

import datetime as dt
import re
from fractions import Fraction as F

_N = r'(-?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)'
_MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december')
_MONTH = r'(' + '|'.join(m[:3] + (f'(?:{m[3:]})?' if m[3:] else '') for m in _MONTHS) + r')\.?'
_DATE = rf'(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {_MONTH},? (\d{{4}})|{_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}}))'
_HEAD = r'^\W*(?:(?:please|hey|hi|ok(?:ay)?|so|quick question)[,:]? )*'
_TAIL = r'(?:,? ?(?:rounded )?(?:(?:to|with) (?:one|two|three|\d) (?:decimals?|decimal places?)|exactly|approximately|roughly|please))*\W*$'
_UNITS = {  # kind -> {pattern: (shown name, size in the base unit)}
    'length': {r'mm|milli?met(?:er|re)s?': ('mm', F(1, 1000)), r'cm|centimet(?:er|re)s?': ('cm', F(1, 100)), r'm|met(?:er|re)s?': ('m', F(1)), r'km|kms|kilomet(?:er|re)s?': ('km', F(1000)),
               r'in|inch(?:es)?': ('inches', F(254, 10000)), r'ft|foot|feet': ('feet', F(3048, 10000)), r'yd|yards?': ('yards', F(9144, 10000)), r'mi|miles?': ('miles', F(1609344, 1000))},
    'mass': {r'mg|milligrams?': ('mg', F(1, 1000)), r'g|grams?|grammes?': ('g', F(1)), r'kg|kgs|kilos?|kilograms?': ('kg', F(1000)), r'tonnes?|metric tons?': ('tonnes', F(1000000)),
             r'oz|ounces?': ('ounces', F(28349523125, 10 ** 9)), r'lbs?|pounds?': ('pounds', F(45359237, 100000))},
    'volume': {r'ml|millilit(?:er|re)s?': ('ml', F(1, 1000)), r'cl|centilit(?:er|re)s?': ('cl', F(1, 100)), r'l|lit(?:er|re)s?': ('litres', F(1))},
    'time': {r'sec(?:ond)?s?': ('seconds', F(1)), r'min(?:ute)?s?': ('minutes', F(60)), r'h|hrs?|hours?': ('hours', F(3600)), r'days?': ('days', F(86400)), r'weeks?': ('weeks', F(604800))},
    'speed': {r'km/?h|kmph|kph|kilomet(?:er|re)s? (?:per|an) hour': ('km/h', F(1000, 3600)), r'm/s|mps|met(?:er|re)s? (?:per|a) second': ('m/s', F(1)), r'mph|miles? (?:per|an) hour': ('mph', F(1609344, 3600000))},
}
_TEMPERATURE = {r'(?:degrees? |° ?)?(?:celsius|centigrade|c)': 'C', r'(?:degrees? |° ?)?(?:fahrenheit|f)': 'F', r'(?:degrees? )?(?:kelvins?|k)': 'K'}
_ANY_UNIT = '|'.join(sorted((p for kind in _UNITS.values() for p in kind), key=len, reverse=True)) + '|' + '|'.join(_TEMPERATURE)
_CONVERT = [re.compile(_HEAD + p + _TAIL, re.I) for p in (
    rf'(?:convert|change) {_N} ?(?P<a>{_ANY_UNIT}) (?:in)?to (?P<b>{_ANY_UNIT})',
    rf"(?:what(?:'s| is| are)|how much is|express) {_N} ?(?P<a>{_ANY_UNIT}) (?:in|to|as) (?P<b>{_ANY_UNIT})",
    rf'how many (?P<b>{_ANY_UNIT}) (?:is|are|are in|are there in|is in|in|make|equals?) {_N} ?(?P<a>{_ANY_UNIT})',
    rf'{_N} ?(?P<a>{_ANY_UNIT}) (?:in|to) (?P<b>{_ANY_UNIT})')]
_AXES = [('oldest', 'youngest', 'older', 'younger'), ('tallest', 'shortest', 'taller', 'shorter'), ('fastest', 'slowest', 'faster', 'slower'), ('heaviest', 'lightest', 'heavier', 'lighter'),
         ('richest', 'poorest', 'richer', 'poorer'), ('biggest', 'smallest', 'bigger', 'smaller'), ('highest', 'lowest', 'higher', 'lower'), ('longest', 'shortest', 'longer', 'shorter')]


def _number(text): return F(text.replace(',', ''))


def _show(value, places=6):
    """A number as a person writes it: exact when it is short, else with an honest 'about'."""
    value = F(value)
    if value.denominator == 1: return f'{int(value):,}' if abs(value) >= 10000 else str(int(value))
    text = f'{float(value):.{places}f}'.rstrip('0').rstrip('.')
    return text if F(text) == value else 'about ' + text


def _unit(word):
    for kind, table in _UNITS.items():
        for pattern, (name, size) in table.items():
            if re.fullmatch(pattern, word, re.I): return kind, name, size
    for pattern, name in _TEMPERATURE.items():
        if re.fullmatch(pattern, word, re.I): return 'temperature', name, None
    return None


def _conversion(text):
    for pattern in _CONVERT:
        m = pattern.match(text)
        if not m: continue
        a, b, value = _unit(m['a']), _unit(m['b']), _number(m[1] if m.re.pattern.find('(?P<b>') > m.re.pattern.find(_N) else m[2])
        if not a or not b or a[0] != b[0] or a[1] == b[1]: return ''
        if a[0] == 'temperature':
            celsius = value if a[1] == 'C' else (value - 32) * F(5, 9) if a[1] == 'F' else value - F(27315, 100)
            result = celsius if b[1] == 'C' else celsius * F(9, 5) + 32 if b[1] == 'F' else celsius + F(27315, 100)
            sign = {'C': '°C', 'F': '°F', 'K': ' K'}
            return f'{_show(value)}{sign[a[1]]} = {_show(result)}{sign[b[1]]}'
        if value < 0: return ''
        return f'{_show(value)} {a[1]} = {_show(value * a[2] / b[2])} {b[1]}'
    return ''


def _date(groups):
    d, m, y, m2, d2, y2 = groups
    month = next(i for i, name in enumerate(_MONTHS, 1) if name.startswith((m or m2).lower()[:3]))
    try: return dt.date(int(y or y2), month, int(d or d2))
    except ValueError: return None


def _dates(text):
    long = lambda x: f'{x:%A} {x.day} {x:%B %Y}'
    m = re.match(_HEAD + rf'(?:what|which) (?:date|day) (?:is|was|will be|falls) (\d{{1,5}}) (days?|weeks?) (after|from|before) {_DATE}\W*$', text, re.I)
    if m:
        start = _date(m.groups()[3:])
        if not start: return ''
        days = int(m[1]) * (7 if m[2].lower().startswith('w') else 1)
        try: return f'{m[1]} {m[2]} {m[3].lower()} {long(start)} is {long(start + dt.timedelta(days=-days if m[3].lower() == "before" else days))}'
        except OverflowError: return ''
    m = re.match(_HEAD + rf'how many days (?:are there |are |is it )?(?:from|between) {_DATE} (?:to|until|till|and) {_DATE}\W*$', text, re.I)
    if m:
        a, b = _date(m.groups()[:6]), _date(m.groups()[6:])
        if a and b and b > a: return f'from {long(a)} to {long(b)} are {(b - a).days} days ({(b - a).days + 1} when both the first and the last day are counted)'
    return ''


def _clock(text):
    m = re.match(_HEAD + r"(?:a|an|the|my|our) [a-z ]{2,30}? (?:starts?|begins?) at (\d{1,2})(?:[:.](\d{2}))? ?(am|pm|a\.m\.|p\.m\.)? and (?:lasts|takes|runs|goes on) (?:for )?(?:(\d{1,2}) ?(?:hours?|hrs?|h))?(?: ?(?:and )?(\d{1,3}) ?(?:minutes?|mins?|min))?[.,;]? "
                 r"(?:when|(?:at )?what time) (?:does|will|is) (?:it|the [a-z]+) (?:end|finish|over|be over)\W*$", text, re.I)
    if not m or not (m[4] or m[5]) or not (m[2] or m[3]): return ''
    hour, minute, half = int(m[1]), int(m[2] or 0), (m[3] or '').lower().replace('.', '')
    if minute > 59 or hour > (12 if half else 23) or half and not hour: return ''
    start = (hour % 12 + (12 if half == 'pm' else 0) if half else hour) * 60 + minute
    end = start + int(m[4] or 0) * 60 + int(m[5] or 0)
    late = '' if end < 1440 else ' the next day' if end < 2880 else None
    if late is None: return ''
    show = lambda t: f'{t // 60 % 24:02d}:{t % 60:02d} ({t // 60 % 12 or 12}:{t % 60:02d} {"pm" if t // 60 % 24 >= 12 else "am"})'
    return f'it ends at {show(end)}{late}'


def _money(text):
    thing = r"(?:a|an|the|my|these|this|those)? ?[a-z][a-z' -]{1,40}?"
    cur = r'(?:rs\.? ?|₹ ?|\$ ?|€ ?|£ ?|inr )?'
    word = r'(?: ?(?:rupees?|rs|dollars?|euros?|pounds?|inr))?'
    ask = r'(?:what|how much) (?:do|will|would|should|must) (?:i|we|you) (?:have to )?pay|what(?:\'s| is) the (?:final|sale|new|discounted|reduced) price|how much (?:is|does) it(?: cost)?(?: now)?'
    m = re.match(_HEAD + rf'{thing} (?:costs?|is priced at|are priced at|is|are) {cur}{_N}{word}(?:,| and| but)?(?: it)?(?: is| are| has| have| comes with| come with)? (?:now )?(?:a )?{_N} ?(?:%|percent|per cent) (?:off|discount)[.,;]? (?:{ask})(?: for (?:it|them))?\W*$', text, re.I)
    if m:
        price, off = _number(m[1]), _number(m[2])
        if price > 0 and 0 < off < 100: return f'{_show(off)}% of {_show(price)} is {_show(price * off / 100)}; {_show(price)} − {_show(price * off / 100)} = {_show(price * (100 - off) / 100)} to pay'
    m = re.match(_HEAD + rf'(\d{{1,3}}) (?:friends|people|persons|students|colleagues|of us) (?:share|split|divide) (?:a|the) (?:bill|cost|price|total|sum|rent) of {cur}{_N}{word} (?:equally|evenly)[.,;]? how much (?:does|must|should|will) each(?: one| person| of (?:them|us))? (?:pay|owe|give)\W*$', text, re.I)
    if m and int(m[1]) > 0:
        return f'{_show(_number(m[2]))} ÷ {m[1]} = {_show(_number(m[2]) / int(m[1]), 2)} each'
    return ''


def _numbers(text):
    m = re.match(_HEAD + rf'(?:which|what)(?: number)? is (?:the )?(bigger|larger|greater|higher|smaller|lower|less)(?: number)?[,:;]? (?:is it )?{_N} or {_N}\W*$', text, re.I)
    if m:
        a, b = _number(m[2]), _number(m[3])
        if a == b: return f'{m[2]} and {m[3]} are equal'
        low = m[1].lower() in ('smaller', 'lower', 'less')
        winner = m[2] if (a < b) == low else m[3]
        return f'as numbers, {winner} is the {"smaller" if low else "larger"} one'
    m = re.match(_HEAD + rf"(?:what(?:'s| is)|find|calculate|give me) the (?:average|mean|arithmetic mean) of ((?:{_N}(?:,? and |, ?| )?){{2,20}}){_TAIL}", text, re.I)
    if m:
        values = [_number(v) for v in re.findall(_N, re.sub(r',(?=\s)', ' ', m[1]))]
        if len(values) >= 2: return f'the sum is {_show(sum(values))} and the average of the {len(values)} numbers is {_show(sum(values) / len(values))}'
    return ''


def _order(text):
    """"A is older than B. B is older than C. Who is the youngest?" when the statements settle it."""
    parts = [p.strip() for p in re.split(r'[.;,\n]+(?: and)?|\band\b', text.strip().rstrip('?!. ')) if p.strip()]
    if len(parts) < 3 or len(parts) > 8: return ''
    ask = re.fullmatch(r'(?:so )?(?:who|which(?: one)?|which of them)(?: of them| of the \w+)? is (?:the )?([a-z]+est)(?: one| of (?:all|them)| person)?', parts[-1], re.I)
    if not ask: return ''
    for high, low, more, less in _AXES:
        if ask[1].lower() not in (high, low): continue
        above = {}
        for p in parts[:-1]:
            m = re.fullmatch(rf'([A-Z][\w-]*) is ({more}|{less}) than ([A-Z][\w-]*)', p)
            if not m or m[1] == m[3]: break
            a, b = (m[1], m[3]) if m[2] == more else (m[3], m[1])
            above.setdefault(a, set()).add(b); above.setdefault(b, set())
        else:
            rest, order = {k: set(v) for k, v in above.items()}, []
            while rest:
                free = [k for k in rest if not any(k in v for v in rest.values())]
                if len(free) != 1: return ''  # a tie, an open order or a circle: the model has to look at it
                order.append(free[0]); rest.pop(free[0])
            return f'from {high} to {low}: {", ".join(order)}; the {ask[1].lower()} is {order[0] if ask[1].lower() == high else order[-1]}'
    return ''


def quick_facts(text):
    """The computed answer as a note for the model, or '' when the message is anything but such a question."""
    value = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not 5 <= len(value) <= 320: return ''
    for find in (_conversion, _dates, _clock, _money, _numbers, _order):
        try: fact = find(value)
        except (ValueError, ZeroDivisionError, OverflowError): fact = ''
        if fact: return 'Worked out by the app (exact): ' + fact + '. Give this result in one or two plain sentences, with the short working if it helps.'
    return ''
