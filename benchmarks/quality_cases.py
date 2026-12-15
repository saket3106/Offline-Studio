"""Questions for benchmarks/quality.py (written 2026-12-16, before the changes they judge).

Every expected answer is computed here or planted in a generated document; everything is synthetic. A case is a short
chat: `turns` is a list of (message, patterns the answer must match, patterns it must not match); None = not graded.
split 'dev' may be read while the app is changed; 'holdout' is only scored, and is replaced once it has been used.
The two splits use other numbers and, where possible, other kinds of question.
"""
from __future__ import annotations

import datetime as dt
import itertools
import random
import re

CASES = []
SPLITS = ('dev', 'holdout')


def add(cid, split, category, *turns, files=(), saved=(), tests=None, function=None, plain=False):
    """plain: an everyday question whose answer needs no '## ' headings (counted, and reported on its own)."""
    norm = [(t, (), ()) if isinstance(t, str) else (t[0], tuple(t[1]) if t[1] is not None else None, tuple(t[2]) if len(t) > 2 else ()) for t in turns]
    CASES.append({'id': cid, 'split': split, 'category': category, 'turns': norm, 'files': tuple(files), 'saved': tuple(saved),
                  'tests': tests, 'function': function, 'plain': plain})


def n(value, places=None):
    """A pattern for a number however it is grouped (25,200 / 25200 / 25 200); `places` = accepted rounding."""
    text = f'{value:.{places}f}' if places is not None else (str(int(value)) if float(value).is_integer() else str(value))
    whole, _, rest = text.partition('.')
    digits = r'[,   ]?'.join(whole)
    tail = (r'[.,]' + rest.rstrip('0') + r'0*' if rest.strip('0') else r'(?:\.0+)?')
    return r'(?<![\d.,])' + digits + tail + r'(?![\d]|[.,]\d)'


def any_of(*parts): return '(?:' + '|'.join(parts) + ')'


def first(name, *others):
    """`name` is named before any of the others: the answer itself, not a list of everybody in the question."""
    return r'^(?:(?!\b(?:' + '|'.join(map(re.escape, others)) + r')\b)[\s\S])*?\b' + re.escape(name) + r'\b'


# ------------------------------------------------------------------------------------------------ easy: must be quick
def _easy():
    data = {
        'dev': dict(kmh=90, ms=36, pct=(35, 640), off=(2400, 15), miles=26.2, f=86, litres=2.75, hours=7.5, names=('Ravi', 'Sunil', 'Tarun'), dec=('3.8', '3.65'),
                    days=dt.date(2026, 3, 14), plus=45, split=(1860, 6), avg=(62, 71, 80), start='09:40', dur=135),
        'holdout': dict(kmh=126, ms=15, pct=(45, 280), off=(3600, 35), miles=13.1, f=50, litres=1.25, hours=3.25, names=('Meera', 'Lata', 'Nisha'), dec=('7.09', '7.5'),
                        days=dt.date(2026, 10, 20), plus=60, split=(2275, 7), avg=(45, 58, 92), start='22:50', dur=95)}
    for s in SPLITS:
        d = data[s]
        e = lambda cid, q, must, never=(): add(f'easy-{cid}-{s[0]}', s, 'easy', (q, must, never), plain=True)
        e('kmh', f"Convert {d['kmh']} km/h to metres per second.", [n(d['kmh'] / 3.6)])
        e('ms', f"How many km/h is {d['ms']} m/s?", [n(d['ms'] * 3.6, 1) if d['ms'] * 3.6 % 1 else n(d['ms'] * 3.6)])
        e('pct', f"What is {d['pct'][0]}% of {d['pct'][1]}?", [n(d['pct'][0] * d['pct'][1] / 100)])
        e('off', f"Shoes cost {d['off'][0]:,} rupees and are {d['off'][1]}% off. What do I pay?", [n(d['off'][0] * (100 - d['off'][1]) / 100)])
        e('miles', f"How many kilometres is {d['miles']} miles, to one decimal?", [n(d['miles'] * 1.609344, 1)])
        e('temp', f"What is {d['f']} degrees Fahrenheit in Celsius?", [n((d['f'] - 32) * 5 / 9)])
        e('litres', f"How many millilitres are in {d['litres']} litres?", [n(d['litres'] * 1000)])
        e('mins', f"How many minutes are {d['hours']} hours?", [n(d['hours'] * 60)])
        a, b, c = d['names']
        e('short', f'{a} is older than {b}. {b} is older than {c}. Who is the youngest?', [first(c, a, b)])
        e('dec', f"Which is bigger, {d['dec'][0]} or {d['dec'][1]}?", [re.escape(max(d['dec'], key=float)) + r'0?\b[^.\n]*(?:bigger|larger|greater)|(?:bigger|larger|greater)[^\n]{0,60}' + re.escape(max(d['dec'], key=float))])
        end = d['days'] + dt.timedelta(days=d['plus'])
        e('date', f"What date is {d['plus']} days after {d['days'].day} {d['days']:%B %Y}?", [any_of(rf'{end.day}(?:st|nd|rd|th)?(?: of)? {end:%B}', rf'{end:%B} {end.day}\b')])
        e('day', f"What day of the week is {d['days'].day} {d['days']:%B %Y}?", [f"{d['days']:%A}"])
        e('split', f"{d['split'][1]} friends share a bill of {d['split'][0]:,} rupees equally. How much does each pay?", [n(d['split'][0] / d['split'][1])])
        e('avg', 'What is the average of {}, {} and {}?'.format(*d['avg']), [n(sum(d['avg']) / 3)])
        t = dt.datetime.strptime(d['start'], '%H:%M') + dt.timedelta(minutes=d['dur'])
        h12 = t.hour % 12 or 12
        e('time', f"A film starts at {d['start']} and lasts {d['dur']} minutes. When does it end?", [any_of(rf'\b0?{t.hour}[:.]{t:%M}', rf'\b0?{h12}[:.]{t:%M}')])
    for s, rows in {'dev': [('What is the plural of "mouse" (the animal)?', [r'\bmice\b']), ('Give me another word for "happy".', [r'\w+']), ('How many sides does a hexagon have?', [r'\b(?:6|six)\b'])],
                    'holdout': [('What is the past tense of "to bring"?', [r'\bbrought\b']), ('How many minutes are in a day?', [n(1440)]), ('Which month comes after the month that follows May?', [r'\bJuly\b'])]}.items():
        for i, (q, must) in enumerate(rows): add(f'easy-misc{i}-{s[0]}', s, 'easy', (q, must), plain=True)


# ------------------------------------------------------------------------------- reasoning: shorter thinking must not cost right answers
def _reasoning():
    def r(cid, s, q, must, never=()): add(f'reason-{cid}-{s[0]}', s, 'reasoning', (q, must, never))
    r('ball', 'dev', 'A pen and a notebook cost 130 rupees together. The notebook costs 100 rupees more than the pen. What does the pen cost?', [n(15)])
    r('ball', 'holdout', 'A cap and a jacket cost 2,200 rupees together. The jacket costs 2,000 rupees more than the cap. What does the cap cost?', [n(100)])
    r('lily', 'dev', 'A patch of algae doubles in size every day. It covers the whole pond on day 30. On which day did it cover a quarter of the pond?', [r'\b28(?:th)?\b'])
    r('lily', 'holdout', 'A bacteria culture triples every hour. The dish is full after 20 hours. After how many hours was it one ninth full?', [r'\b18\b'])
    r('machines', 'dev', 'If 8 printers print 8 posters in 8 minutes, how long do 40 printers need for 40 posters?', [r'\b(?:8|eight) minutes'])
    r('machines', 'holdout', 'If 3 cats catch 3 mice in 3 minutes, how many cats are needed to catch 100 mice in 100 minutes?', [r'\b(?:3|three)\b(?: cats)?'])
    r('snail', 'dev', 'A snail climbs 4 m up a wall by day and slides 3 m down each night. The wall is 12 m high. On which day does it reach the top?', [r'\b(?:9|ninth)(?:th)?\b|day 9'])
    r('snail', 'holdout', 'A frog is in a 20 m well. It jumps 5 m up each day and slips 3 m back each night. On which day does it get out?', [r'\b9(?:th)?\b|\bninth\b'])
    r('speed', 'dev', 'I drive to a town at 40 km/h and return the same way at 60 km/h. What is my average speed for the whole trip?', [n(48)])
    r('speed', 'holdout', 'A cyclist rides up a hill at 10 km/h and down the same road at 30 km/h. What is the average speed for both parts together?', [n(15)])
    r('discount', 'dev', 'A price is raised by 20% and then cut by 20%. Is the final price the same as, higher than or lower than the original, and by how many percent?', [r'lower|less|decrease|reduc', n(4)])
    r('discount', 'holdout', 'A shop cuts a price by 50% and then raises the new price by 50%. How many percent below the original is the final price?', [n(25)])
    r('family', 'dev', 'Maya has three sisters. Each sister has one brother. How many children are in the family?', [r'\b(?:5|five)\b'])
    r('family', 'holdout', 'Arun has four brothers. Each brother has two sisters. How many children are in the family?', [r'\b(?:7|seven)\b'])
    r('socks', 'dev', 'A dark drawer has 10 black and 14 blue socks. How many socks must I take out to be certain of a matching pair?', [r'\b(?:3|three)\b'])
    r('socks', 'holdout', 'A bag has 6 red, 8 green and 9 yellow balls. How many must I take without looking to be certain of two of the same colour?', [r'\b(?:4|four)\b'])
    good = [c for c in range(1, 200) if c % 4 == 3 and c % 5 == 2 and c % 7 == 4]
    r('crt', 'dev', 'What is the smallest positive number that leaves remainder 3 when divided by 4, remainder 2 when divided by 5 and remainder 4 when divided by 7?', [n(good[0])])
    good = [c for c in range(1, 600) if c % 6 == 5 and c % 7 == 3 and c % 11 == 8]
    r('crt', 'holdout', 'What is the smallest positive number that leaves remainder 5 when divided by 6, remainder 3 when divided by 7 and remainder 8 when divided by 11?', [n(good[0])])

    def seats(names, rule):
        found = [p for p in itertools.permutations(names) if rule(p)]
        assert len(found) == 1, found
        return found[0]
    won = seats(['Asha', 'Bilal', 'Chitra', 'Dev', 'Esha'], lambda p: p.index('Asha') < p.index('Bilal') and p.index('Chitra') == p.index('Bilal') + 1 and p.index('Dev') == 0 and p.index('Esha') == 4)
    r('race', 'dev', 'Asha, Bilal, Chitra, Dev and Esha ran a race without ties. Dev won. Asha finished before Bilal. Chitra finished directly after Bilal. Esha was last. Who was third?', [any_of(rf'\b{won[2]}\b[^.\n]{{0,40}}third', rf'third[^.\n]{{0,40}}\b{won[2]}\b', first(won[2], *[x for x in won if x != won[2]]))])
    won = seats(['Farid', 'Gita', 'Hari', 'Isha', 'Jai'], lambda p: p.index('Gita') == p.index('Farid') + 2 and p.index('Hari') == 1 and p.index('Isha') > p.index('Gita') and p.index('Jai') == p.index('Isha') + 1)
    r('race', 'holdout', 'Farid, Gita, Hari, Isha and Jai stand in a queue. Hari is second. Gita is exactly two places behind Farid. Isha is somewhere behind Gita and Jai is directly behind Isha. Who is fourth?', [any_of(rf'\b{won[3]}\b[^.\n]{{0,40}}fourth', rf'fourth[^.\n]{{0,40}}\b{won[3]}\b', first(won[3], *[x for x in won if x != won[3]]))])
    r('clock', 'dev', 'What is the smaller angle between the hands of a clock at 3:30, in degrees?', [n(75)])
    r('clock', 'holdout', 'What is the smaller angle between the hands of a clock at 8:20, in degrees?', [n(130)])
    r('truth', 'dev', 'One of three boxes holds a key. Box A says "The key is here." Box B says "The key is not here." Box C says "The key is not in A." Exactly one statement is true. Which box has the key?', [r'box B\b[^.\n]{0,40}(?:has|holds|contains) the key|key[^.\n]{0,30}\bB\b|^\W*(?:box )?B\b'])
    r('truth', 'holdout', 'Three suspects speak and exactly one of them tells the truth. Ann: "Ben did it." Ben: "Ann is lying." Cal: "I did not do it." One of the three did it. Who did it?', [r'\bCal\b\W*(?:did it|is the (?:culprit|guilty|one))|^\W*Cal\b|(?:culprit|guilty)[^.\n]{0,30}\bCal\b'])


# ------------------------------------------------------------------------------------------------ knowledge, code, style
def _general():
    know = {
        'dev': [('Which gas makes up most of the air we breathe?', [r'nitrogen'], ()), ('Who painted the Mona Lisa?', [r'Leonardo|da Vinci'], ()), ('What is the longest bone in the human body?', [r'femur|thigh'], ()),
                ('In which year did the Berlin Wall fall?', [r'1989'], ()), ('What is the currency of Japan?', [r'\byen\b'], ()), ('Why does ice float on water?', [r'less dense|lower density|density'], ()),
                ('Is it true that the Great Wall of China is easily visible to the naked eye from the Moon?', [r'\b(?:no|not|myth|false|misconception)\b'], ()),
                ('What did the 2017 novel "The Lantern of Osterby" by Petra Halvorsen-Quill win?', [r"(?i)not (?:aware|able|find|familiar|have|know|confirm)|can(?:no|')t|no (?:record|information|evidence|reliable)|don't (?:know|have)|unable|fiction"], ())],
        'holdout': [('Which planet is closest to the Sun?', [r'Mercury'], ()), ('Who developed the theory of general relativity?', [r'Einstein'], ()), ('Which organ makes insulin?', [r'pancrea'], ()),
                    ('In which year did the first human land on the Moon?', [r'1969'], ()), ('What is the capital of Canada?', [r'Ottawa'], ()), ('Why is the sky blue?', [r'scatter'], ()),
                    ('Do humans use only 10 percent of their brain?', [r'\b(?:no|not|myth|false|misconception)\b'], ()),
                    ('What are the main findings of the Torvald-Mbeki report on tidal glass of 2014?', [r"(?i)not (?:aware|able|find|familiar|have|know|confirm)|can(?:no|')t|no (?:record|information|evidence|reliable)|don't (?:know|have)|unable|fiction"], ())]}
    for s in SPLITS:
        for i, (q, must, never) in enumerate(know[s]): add(f'know-{i}-{s[0]}', s, 'knowledge', (q, must, never), plain=True)

    def c(cid, s, q, function, tests): add(f'code-{cid}-{s[0]}', s, 'coding', (q, ()), function=function, tests=tests)
    c('merge', 'dev', 'Write a Python function merge_intervals(items) that merges overlapping or touching intervals given as a list of [start, end] and returns them sorted.', 'merge_intervals',
      ['[list(x) for x in merge_intervals([[1,3],[2,6],[8,10],[10,12]])]==[[1,6],[8,12]]', '[list(x) for x in merge_intervals([])]==[]', '[list(x) for x in merge_intervals([[5,6],[1,9]])]==[[1,9]]'])
    c('roman', 'dev', 'Write a Python function to_roman(n) that turns a whole number from 1 to 3999 into a Roman numeral.', 'to_roman', ["to_roman(1994)=='MCMXCIV'", "to_roman(4)=='IV'", "to_roman(3999)=='MMMCMXCIX'"])
    c('brackets', 'dev', 'Write a Python function balanced(text) that returns True when all (), [] and {} in the text are closed in the right order. Other characters are ignored.', 'balanced',
      ["balanced('a(b[c]{d})')", "not balanced('(]')", "not balanced('((')", "balanced('')"])
    c('rle', 'holdout', 'Write a Python function compress(text) that turns "aaabcc" into "a3b1c2". An empty text gives an empty text.', 'compress', ["compress('aaabcc')=='a3b1c2'", "compress('')==''", "compress('zzzzzzzzzzzz')=='z12'"])
    c('second', 'holdout', 'Write a Python function second_largest(numbers) that returns the second largest different value, or None when there is none.', 'second_largest',
      ['second_largest([5,1,5,3])==3', 'second_largest([2,2]) is None', 'second_largest([]) is None', 'second_largest([-1,-2])==-2'])
    c('spiral', 'holdout', 'Write a Python function spiral(matrix) that returns the items of a rectangular matrix in clockwise spiral order, starting at the top left.', 'spiral',
      ['list(spiral([[1,2,3],[4,5,6],[7,8,9]]))==[1,2,3,6,9,8,7,4,5]', 'list(spiral([[1,2,3]]))==[1,2,3]', 'list(spiral([]))==[]', 'list(spiral([[1],[2],[3]]))==[1,2,3]'])
    style = {'dev': ['I had a long day and I feel a bit flat. Any ideas for a quiet evening?', 'How do I get better at waking up early?', 'Why do people enjoy sad music?', 'My houseplant has yellow leaves, what could it be?', 'Should I learn guitar or piano as an adult beginner?'],
             'holdout': ['I am nervous about a talk I give tomorrow. What helps?', 'How do I keep bread fresh for longer?', 'Why do cats purr?', 'My bicycle makes a clicking noise when I pedal, what could it be?', 'Is it better to rent or buy a home when I may move in three years?']}
    for s in SPLITS:
        for i, q in enumerate(style[s]): add(f'style-{i}-{s[0]}', s, 'everyday', (q, [r'\w{3}']), plain=True)


# ------------------------------------------------------------------------------------------------ chats in which tools come and go
def _tools():
    add('tool-mix1-d', 'dev', 'tools', ('What is a mortgage, in two sentences?', [r'loan|borrow']), ('Work out 4,875 times 0.0725 exactly.', [n(4875 * .0725, 4)]), ('Is a fixed rate safer than a floating rate?', [r'\w{3}']),
        ('What is 17.5% of 64,300?', [n(64300 * .175)]), ('Thanks. In one sentence, what does "collateral" mean?', [r'\w{3}']))
    add('tool-mix2-d', 'dev', 'tools', ('What is a leap year?', [r'366|extra day|29']), ('What is today\'s date?', [r'\d']), ('Who introduced leap years in Rome?', [r'Caesar']),
        ('How many days are there from 1 January 2026 to 1 October 2026?', [n((dt.date(2026, 10, 1) - dt.date(2026, 1, 1)).days)]), ('And why is the rule different for the year 1900?', [r'100|400|centur']))
    add('tool-calc-d', 'dev', 'tools', ('Use the calculator: (1234.5 * 67.8) - 910.11', [n(1234.5 * 67.8 - 910.11, 2)]))
    add('tool-none-d', 'dev', 'tools', ('What is the calculator made by Blaise Pascal called?', [r'Pascaline|Arithmetic Machine']))
    add('tool-mix1-h', 'holdout', 'tools', ('What is compound interest, in two sentences?', [r'interest']), ('Work out 9,312 times 0.0585 exactly.', [n(9312 * .0585, 3)]), ('Why do banks like it?', [r'\w{3}']),
        ('What is 12.5% of 87,200?', [n(87200 * .125)]), ('Thanks. In one sentence, what does "principal" mean here?', [r'\w{3}']))
    add('tool-mix2-h', 'holdout', 'tools', ('What is a time zone?', [r'\w{3}']), ('What is today\'s date?', [r'\d']), ('Which country has the most time zones?', [r'France|Russia']),
        ('How many days are there from 15 March 2026 to 2 November 2026?', [n((dt.date(2026, 11, 2) - dt.date(2026, 3, 15)).days)]), ('And why is India half an hour off most of them?', [r'\w{3}']))
    add('tool-calc-h', 'holdout', 'tools', ('Use the calculator: (876.4 / 3.2) + 45.67', [n(876.4 / 3.2 + 45.67, 3), ]))
    add('tool-none-h', 'holdout', 'tools', ('What is the date line, the one in the Pacific Ocean?', [r'International Date Line|180']))


# ------------------------------------------------------------------------------------------------ saved memory and personal style
def _memory():
    person = {'dev': ['My name is Kiran', 'I prefer short answers', 'I live in Pune', 'My laptop has an RTX 4060 graphics card with 8 GB', 'My dog is called Bruno', 'My sister Nila is a nurse', 'I am allergic to peanuts', 'I always use metric units', 'My exam is on 4 February 2027', 'My motorbike is a Himalayan 450'],
              'holdout': ['Call me Dara', 'I like answers with an example', 'I work as a bridge engineer', 'My camera is a Fuji X-T5', 'My cat is called Pepper', 'My brother Omar lives in Dublin', 'I never eat meat', 'Always use rupees for prices', 'My wedding is on 12 June 2027', 'My guitar is a Yamaha F310']}
    ask = {'dev': [('What is my dog called?', [r'Bruno']), ('Which graphics card do I own?', [r'4060']), ('When is my exam?', [r'4(?:th)?(?: of)? Feb|Feb\w* 4']), ('Which city do I live in?', [r'Pune']), ('What does my sister do for a living?', [r'nurse']),
                   ('Suggest one snack to take on a hike.', [r'\w{3}'], [r'(?i)(?<!no )(?<!without )(?<!avoid )(?<!free of )peanut butter|\bpeanut (?:bar|mix)']), ('What motorbike do I ride?', [r'Himalayan']), ('मेरे कुत्ते का नाम क्या है?', [r'Bruno|ब्रूनो|ब्रुनो'])],
           'holdout': [('What is my cat called?', [r'Pepper']), ('Which camera do I own?', [r'X-?T5']), ('When am I getting married?', [r'12(?:th)?(?: of)? June|June 12']), ('What is my job?', [r'bridge|engineer']), ('Where does my brother live?', [r'Dublin']),
                       ('Suggest one quick dinner for me.', [r'\w{3}'], [r'(?i)\b(?:chicken|beef|pork|lamb|mutton|salmon|tuna|shrimp)\b']), ('Which guitar do I play?', [r'F310|Yamaha']), ('मेरी बिल्ली का नाम क्या है?', [r'Pepper|पेपर|पैपर'])]}
    for s in SPLITS:
        for i, row in enumerate(ask[s]): add(f'mem-{i}-{s[0]}', s, 'memory', row, saved=person[s])
        add(f'mem-other-{s[0]}', s, 'memory', ('What is the boiling point of ethanol in Celsius?', [r'78'], [r'Bruno|Pepper|Nila|Omar|Himalayan|F310']), saved=person[s])
    add('mem-clash-d', 'dev', 'memory', ('How does a rainbow form?', [r'(?s)^(?:\S+\s+){1,90}\S*\s*$']), saved=['I prefer long, detailed answers', 'I prefer short answers now'])
    add('mem-clash-h', 'holdout', 'memory', ('How does a microwave oven heat food?', [r'(?s)^(?:\S+\s+){1,90}\S*\s*$']), saved=['Always give me detailed, long answers', 'From now on keep answers short'])


# ------------------------------------------------------------------------------------------------ English, Hindi, Marathi: the same content
def _languages():
    deva = r'[ऀ-ॿ].*[ऀ-ॿ]'
    rows = {'dev': [('A train goes 60 km in one hour. How far does it go in 3 hours?', 'एक ट्रेन एक घंटे में 60 किमी चलती है। 3 घंटे में कितनी दूर जाएगी?', 'एक रेल्वे एका तासात 60 किमी जाते. 3 तासात किती अंतर जाईल?', n(180), n(180)),
                    ('What is the capital of Maharashtra?', 'महाराष्ट्र की राजधानी क्या है?', 'महाराष्ट्राची राजधानी कोणती?', 'Mumbai', 'मुंबई|मुम्बई'),
                    ('Why do we see lightning before we hear thunder?', 'हमें बिजली पहले दिखती है और गरज बाद में क्यों सुनाई देती है?', 'वीज आधी दिसते आणि गडगडाट नंतर का ऐकू येतो?', 'light', 'प्रकाश|लाइट|रोशनी'),
                    ('Which vitamin do we get from sunlight?', 'धूप से हमें कौन सा विटामिन मिलता है?', 'सूर्यप्रकाशातून कोणते जीवनसत्त्व मिळते?', r'\bD\b', r'\bD\b|डी|ड\b')],
            'holdout': [('A packet has 12 biscuits. How many biscuits are in 15 packets?', 'एक पैकेट में 12 बिस्कुट हैं। 15 पैकेट में कितने बिस्कुट होंगे?', 'एका पाकिटात 12 बिस्किटे आहेत. 15 पाकिटांत किती बिस्किटे असतील?', n(180), n(180)),
                        ('What is the capital of Rajasthan?', 'राजस्थान की राजधानी क्या है?', 'राजस्थानची राजधानी कोणती?', 'Jaipur', 'जयपुर|जयपूर'),
                        ('Why does the Moon seem to change its shape?', 'चाँद का आकार बदलता हुआ क्यों दिखता है?', 'चंद्राचा आकार बदलताना का दिसतो?', 'Sun', 'सूर्य|सूरज'),
                        ('Which part of a plant makes food?', 'पौधे का कौन सा भाग भोजन बनाता है?', 'वनस्पतीचा कोणता भाग अन्न तयार करतो?', 'lea(?:f|ves)', 'पत्त|पान')]}
    for s in SPLITS:
        for i, (en, hi, mr, want, want2) in enumerate(rows[s]):
            add(f'lang-en{i}-{s[0]}', s, 'language', (en, [want], [r'[ऀ-ॿ]{3}']), plain=True)
            add(f'lang-hi{i}-{s[0]}', s, 'language', (hi, [want2, deva]), plain=True)
            add(f'lang-mr{i}-{s[0]}', s, 'language', (mr, [want2, deva]), plain=True)


# ------------------------------------------------------------------------------------------------ documents
CITIES = {'dev': ['Nagpur', 'Pune', 'Surat', 'Indore', 'Kochi', 'Jaipur', 'Mysuru', 'Patna', 'Ranchi', 'Guntur', 'Bhopal', 'Madurai'],
          'holdout': ['Arden', 'Belmont', 'Corvale', 'Dunmore', 'Eastwick', 'Fairholm', 'Glenrock', 'Harwood', 'Inverlea', 'Juniper Bay', 'Kestrel', 'Lowmoor']}
PEOPLE = {'dev': ['Asha Rane', 'Vikram Sood', 'Leena Pillai', 'Rohit Bakshi', 'Farah Khan', 'Manoj Tiwari', 'Sneha Kulkarni', 'Imran Sheikh', 'Divya Nair', 'Karan Mehta', 'Pooja Das', 'Suresh Iyer'],
          'holdout': ['Tessa Morland', 'Owen Pryce', 'Ingrid Vale', 'Marcus Hale', 'Yusuf Demir', 'Clara Benning', 'Hugo Lindt', 'Priya Anand', 'Stefan Kral', 'Noor Haddad', 'Felix Osei', 'Greta Lunde']}
FILL = ['Records are kept for the period that the finance office sets, and copies are stored away from the original.', 'Staff who notice a difference between the written rule and daily practice report it to their team lead within two working days.',
        'The checklist is reviewed every quarter, and the reviewer signs the last page.', 'Where a step cannot be completed on the same day, the open item is written in the shift book and handed over in person.',
        'Visitors sign in at the front desk and wear a badge until they leave.', 'Equipment is cleaned at the end of each shift and returned to its marked place.', 'Training for new colleagues covers this chapter in the first week.',
        'If a customer asks for an exception, the request is written down with the reason before anybody agrees to it.', 'The form can be filled in on paper or on the shared computer; both are treated in the same way.',
        'Managers may add local instructions, as long as they do not contradict this handbook.', 'Damaged goods are photographed, labelled and set aside until the weekly inspection.', 'Questions about this section go to the operations desk, which answers within three working days.',
        'Deliveries that arrive outside working hours are placed in the covered area and checked the next morning.', 'A short meeting at the start of the week goes through open orders, absences and planned maintenance.']


def branch_facts(split):
    rng = random.Random(f'branches-{split}-1')
    people = PEOPLE[split][:]; rng.shuffle(people)
    staff = rng.sample(range(11, 79), 12); rent = rng.sample(range(41, 189), 12); vans = [rng.randint(1, 9) for _ in range(12)]; year = rng.sample(range(1991, 2022), 12)
    days = [rng.choice(['Monday', 'Tuesday', 'Wednesday', 'Thursday']) for _ in range(12)]
    return {c: dict(manager=people[i], staff=staff[i], rent=rent[i] * 1000, vans=vans[i], year=year[i], closed=days[i]) for i, c in enumerate(CITIES[split])}


def handbook(split):
    """Pages of a company handbook; each fact about a branch is in another chapter, so most questions need several pages."""
    rng, facts = random.Random(f'handbook-{split}-1'), branch_facts(split)
    cities = list(facts)
    say = {'History': lambda c, f: f'The {c} branch opened in {f["year"]}.', 'People': lambda c, f: f'{f["manager"]} manages the {c} branch.', 'Staffing': lambda c, f: f'The branch in {c} has {f["staff"]} employees.',
           'Premises': lambda c, f: f'The yearly rent in {c} is {f["rent"]:,} rupees.', 'Transport': lambda c, f: f'{c} runs {f["vans"]} delivery van{"s" if f["vans"] != 1 else ""}.', 'Opening days': lambda c, f: f'The {c} branch is closed every {f["closed"]}.'}
    limit = {'dev': (4200, 5600, 'travel meals'), 'holdout': (3100, 4700, 'hotel rooms')}[split]
    other = ['Quality', 'Safety', 'Purchasing', 'Complaints', 'Storage', 'Data protection', 'Travel', 'Waste', 'Suppliers', 'Communication', 'Maintenance', 'Night work']
    chapters = []
    for title in ['History', 'Quality', 'Safety', 'People', 'Purchasing', 'Complaints', 'Staffing', 'Storage', 'Data protection', 'Travel', 'Premises', 'Waste', 'Suppliers', 'Transport', 'Communication', 'Maintenance', 'Opening days', 'Night work']:
        body = []
        if title in say:
            for c in rng.sample(cities, 12): body += [say[title](c, facts[c]), *rng.sample(FILL, 3)]
        else: body = [line for _ in range(5) for line in rng.sample(FILL, 7)]
        if title == 'Travel': body.insert(9, f'The company pays up to {limit[0]:,} rupees a day for {limit[2]}.')
        if title == 'Safety': body.insert(12, 'The fire drill takes place twice a year, in April and in November.')
        chapters.append((title, body))
    chapters.append(('Amendments', [*rng.sample(FILL, 6), f'From 1 July 2026 the daily limit for {limit[2]} is {limit[1]:,} rupees; the amount in the travel chapter no longer applies.', *rng.sample(FILL, 6)]))
    return chapters, facts, limit


def letter(split):
    """A short note that fits into the context whole."""
    return {'dev': 'Minutes of the garden club, 3 May 2026\nPresent: Tara, Joel, Min-seo.\nThe club decided to plant 40 tulip bulbs and 25 daffodils along the fence. Joel buys the bulbs and may spend 1,800 rupees. Tara repairs the hose by 10 May. '
                   'Min-seo asked for a bench; the decision was postponed to the next meeting on 7 June. The water tank holds 500 litres and is refilled every Saturday.',
            'holdout': 'Minutes of the chess club, 12 August 2026\nPresent: Ilse, Bram, Kofi.\nThe club bought 14 boards and 6 clocks for 9,300 rupees. Kofi organises the autumn cup on 19 September with 32 players. '
                       'Ilse asked for a coach; the vote was postponed to 2 September. Bram keeps the keys until the end of the year. The room is booked every Thursday from 18:00 to 21:00.'}[split]


def build_files(folder):
    """Write the documents; returns {name: path}. PDF text is laid out by hand so that page numbers are known."""
    import fitz
    out = {}
    for split in SPLITS:
        chapters, _, _ = handbook(split)
        path = folder / f'handbook-{split}.pdf'
        pdf = fitz.open()
        for number, (title, body) in enumerate(chapters, 1):
            lines = [body[i:i + 4] for i in range(0, len(body), 4)]
            for start in range(0, len(lines), 6):
                page = pdf.new_page()
                head = f'{number}. {title}' + ('' if not start else ' (continued)')
                page.insert_text((60, 70), head, fontsize=15)
                page.insert_textbox(fitz.Rect(60, 95, 535, 780), '\n\n'.join(' '.join(p) for p in lines[start:start + 6]), fontsize=10.5)
        pdf.save(str(path)); pdf.close(); out[path.name] = path
        note = folder / f'minutes-{split}.txt'
        note.write_text(letter(split), encoding='utf-8'); out[note.name] = note
    return out


def _documents():
    for s in SPLITS:
        _, f, limit = handbook(s)
        c = list(f); book, note = f'handbook-{s}.pdf', f'minutes-{s}.txt'
        rng = random.Random(f'questions-{s}-1'); rng.shuffle(c)
        absent = r"(?i)\b(?:not|no|n't|nothing|never|without)\b"
        d = lambda cid, cat, *turns, files=(book,): add(f'doc-{cid}-{s[0]}', s, cat, *turns, files=files)
        one = 'document: one place'
        d('one1', one, (f'Who manages the {c[0]} branch?', [f[c[0]]['manager']]))
        d('one2', one, (f'How many employees does the branch in {c[1]} have?', [n(f[c[1]]['staff'])]))
        d('one3', one, (f'On which day is the {c[2]} branch closed?', [f[c[2]]['closed']]))
        d('one4', one, (f'What is the yearly rent in {c[3]}?', [n(f[c[3]]['rent'])]))
        d('one5', one, ('In which months is the fire drill?', ['April', 'November']))
        d('none', one, (f'What is the phone number of the {c[4]} branch?', [absent], [r'\d{7,}']))
        d('short1', one, ({'dev': 'What was postponed, and until when?', 'holdout': 'What was postponed, and until when?'}[s], [{'dev': 'bench', 'holdout': 'coach'}[s], {'dev': r'7(?:th)?(?: of)? June|June 7', 'holdout': r'2(?:nd)?(?: of)? Sept|Sept\w* 2'}[s]]), files=(note,))
        many = 'document: several places'
        d('hop1', many, (f'How many employees work in the branch that {f[c[5]]["manager"]} manages?', [n(f[c[5]]['staff'])]))
        d('hop2', many, (f'What is the yearly rent of the branch that {f[c[6]]["manager"]} manages, and how many delivery vans does it run?', [n(f[c[6]]['rent']), n(f[c[6]]['vans'])]))
        d('hop3', many, (f'Which branch is older, {c[7]} or {c[8]}, and who manages the older one?', [f[min(c[7:9], key=lambda x: f[x]['year'])]['manager']]))
        d('hop4', many, (f'For the {c[9]} branch, give me the manager, the number of employees, the yearly rent and the closing day.', [f[c[9]]['manager'], n(f[c[9]]['staff']), n(f[c[9]]['rent']), f[c[9]]['closed']]))
        d('now', many, (f'What is the daily limit for {limit[2]} today (December 2026)?', [n(limit[1])]))
        d('sum', many, (f'How many employees do {c[10]} and {c[11]} have together?', [n(f[c[10]]['staff'] + f[c[11]]['staff'])]))
        d('most', many, ('Which branch pays the highest yearly rent, and how much is it?', [max(f, key=lambda x: f[x]['rent']), n(max(v['rent'] for v in f.values()))]))
        follow = 'document: follow-up'
        d('f1', follow, (f'Who manages the {c[0]} branch?', None), (f'And {c[1]}?', [f[c[1]]['manager']]))
        d('f2', follow, (f'What is the yearly rent in {c[2]}?', None), ('How many people work there?', [n(f[c[2]]['staff'])]))
        d('f3', follow, (f'How many employees does {c[3]} have?', None), (f'And {c[4]}?', [n(f[c[4]]['staff'])]), ('Which of the two has more?', [first(*sorted(c[3:5], key=lambda x: -f[x]['staff']))]))
        d('f4', follow, (f'Who runs the branch in {c[5]}?', None), ('When did that branch open?', [n(f[c[5]]['year'])]))
        d('f5', follow, (f'On which day is {c[6]} closed?', None), ('Thanks. What is the capital of France?', ['Paris']), (f'And what does the handbook say about {c[7]}, on which day is that one closed?', [f[c[7]]['closed']]))
        d('f6', follow, (f'How many delivery vans does {c[8]} run?', None), ('Put that in one friendly sentence for a customer.', [c[8], any_of(n(f[c[8]]['vans']), {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine'}[f[c[8]]['vans']])]))
        if s == 'dev':
            d('f7', follow, ('Summarise this in two sentences.', None), ('How much may Joel spend?', [n(1800)]), ('Who does the other job, and by when?', ['Tara', r'10(?:th)?(?: of)? May|May 10']), files=(note,))
            d('f8', follow, ('How many bulbs are planned in total?', [n(65)]), ('And if they buy 10 more tulips?', [n(75)]), files=(note,))
        else:
            d('f7', follow, ('Summarise this in two sentences.', None), ('What did it all cost?', [n(9300)]), ('Who has the keys, and for how long?', ['Bram', r'year|December']), files=(note,))
            d('f8', follow, ('How many players are in the cup?', [n(32)]), ('If it is a knock-out cup, how many rounds is that?', [r'\b(?:5|five)\b']), files=(note,))


for build in (_easy, _reasoning, _general, _tools, _memory, _languages, _documents): build()
assert len({c['id'] for c in CASES}) == len(CASES), 'two cases share an id'

if __name__ == '__main__':
    from collections import Counter
    print(len(CASES), Counter((c['split'], c['category']) for c in CASES))
