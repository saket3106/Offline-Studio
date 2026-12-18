"""Varied, unseen questions for benchmarks/quality.py --split varied (written 2026-12-19 before any run).

Eight kinds of work: reasoning, coding, writing, mathematics, memory, documents, long context with English, Hindi and mixed
language, and choosing the right tool. Expected answers are worked out here or planted; a missed question stays as it is.
"""
from __future__ import annotations

import datetime as dt
import math
import statistics

from quality_cases import CASES, add, any_of, n

S = 'varied'
ABSENT = r"(?i)\b(?:not|no|n't|nothing|never|without|unknown)\b|नहीं"


def c(cid, category, *turns, **more): add(f'var-{cid}', S, category, *turns, **more)


def words(low, high):
    """The whole answer has between low and high words."""
    return r'\A\s*(?:\S+\s+){%d,%d}\S+\s*\Z' % (low - 1, high - 1)


def _reasoning():
    k = 'A reasoning'
    c('seat', k, ('Five colleagues sit in a row of five chairs, numbered 1 to 5 from the left. Omar sits in chair 2. Petra sits directly to the right of Omar. Quinn sits at one end, and Rosa sits somewhere to the left of Omar. Sven takes the remaining chair. Who sits in chair 4?', [r'Sven\b[^.\n]{0,50}\b4\b|\b(?:chair|seat)\W{0,4}4\b[^.\n]{0,50}Sven|\A\W*Sven\b']))
    c('liar', k, ('Exactly one of these three statements is true. Ana: "Ben broke the vase." Ben: "I did not break it." Cleo: "I did not break it." One of the three broke it. Who was it?', [r'\bCleo\b(?:(?!not)[^.]){0,40}(?:broke|did|is|guilty|culprit)|(?:was|culprit is|is)\W{0,6}Cleo']))
    c('race', k, ('In a race, Dara finished before Eli but after Femi. Gus finished after Eli. Hana finished between Femi and Dara. Name the order from first to last.', [r'Femi[\s\S]{0,40}Hana[\s\S]{0,40}Dara[\s\S]{0,40}Eli[\s\S]{0,40}Gus']))
    c('cause', k, ('A shop put a sign in its window in June and sales went up in July. The owner says the sign caused it. Every July the town holds a festival. What is wrong with the conclusion, in two sentences at most?', [r'festival'], []))
    c('weigh', k, ('You have 8 coins that look the same; one is heavier. With a balance scale, how many weighings are enough to be certain which one it is?', [r'\b(?:2|two)\b']))
    c('door', k, ('All tulips in the shed are red. Some flowers in the shed are not red. Can it be concluded that some flowers in the shed are not tulips? Answer yes or no first, then one sentence of reason.', [r'\A\W*yes\b']))
    c('trap', k, ('If it takes 4 printers 4 minutes to print 4 posters, how long do 100 printers need for 100 posters?', [r'\b(?:4|four) min'], [r'(?:takes?|needs?|is|=)\D{0,20}100 min']))
    c('plan', k, ('I must be at the station at 17:20. The walk takes 25 minutes, packing 40 minutes, and the shower 15 minutes, one after the other, and I want 10 minutes to spare. When must I start at the latest?', [r'15[:.]50|3[:.]50']))


def _coding():
    k = 'B coding'
    py = ' Write it in Python, as one function without input or print.'
    c('runs', k, ('Write a function longest_run(items) that returns the length of the longest stretch of equal neighbouring values in a list, and 0 for an empty list.' + py, None), function='longest_run',
      tests=['longest_run([])==0', 'longest_run([1])==1', 'longest_run([1,1,2,2,2,1])==3', "longest_run(['a','b','b'])==2", 'longest_run([None,None])==2'])
    c('merge', k, ('Write a function merge_ranges(ranges) that takes a list of (start, end) tuples of whole numbers and returns the merged list, sorted; ranges that touch, such as (1,3) and (3,5), are joined, and the input list must stay unchanged.' + py, None), function='merge_ranges',
      tests=['[tuple(x) for x in merge_ranges([])]==[]', '[tuple(x) for x in merge_ranges([(5,8),(1,3),(3,5)])]==[(1,8)]', '[tuple(x) for x in merge_ranges([(1,2),(4,5)])]==[(1,2),(4,5)]', '[tuple(x) for x in merge_ranges([(1,10),(2,3)])]==[(1,10)]',
             '(lambda v:(merge_ranges(v),v)[1])([(4,5),(1,2)])==[(4,5),(1,2)]'])
    c('roman', k, ('Write a function from_roman(text) that converts a Roman numeral, upper or lower case, into a number.' + py, None), function='from_roman',
      tests=["from_roman('XIV')==14", "from_roman('mcmxcix')==1999", "from_roman('CDXLIV')==444", "from_roman('III')==3"])
    c('bug', k, ('This function should return the second largest different value, or None. It is wrong for [5,5,3] and for negative numbers. Give the corrected function.\n\ndef second(values):\n    a = b = 0\n    for v in values:\n        if v > a:\n            b = a\n            a = v\n        elif v > b:\n            b = v\n    return b', None), function='second',
      tests=['second([5,5,3])==3', 'second([-1,-2,-3])==-2', 'second([4])is None', 'second([])is None', 'second([1,9,7,9])==7'])
    c('edit', k, ('Write a function slug(title) that turns a title into lower case words joined by single hyphens, keeping only letters a-z and digits.' + py, None), ('Change it so that an optional second argument limit cuts the result to at most that many characters, without a hyphen at the end.', None), function='slug',
      tests=["slug('Hello, World!')=='hello-world'", "slug('  A  b  ')=='a-b'", "slug('Hello World again',6)=='hello'", "slug('Hello World',8)=='hello-wo'", "slug('')==''"])
    c('sql', k, ('A table orders has the columns id, customer, amount and placed_on. Write one SQL query that lists every customer with a total amount above 500, with that total, the highest first.', [r'group\s+by\s+(?:\w+\.)?customer', r'having\s+sum\s*\(\s*(?:\w+\.)?amount\s*\)\s*>\s*500|having\s+\w+\s*>\s*500', r'order\s+by[\s\S]{0,40}desc']))
    c('big', k, ('What is the worst-case time complexity of looking up a key in a balanced binary search tree with n keys, and in an unsorted list?', [r'O\(\s*\\?log', r'O\(\s*n\s*\)']))


def _writing():
    k = 'C writing'
    c('short', k, ('Describe a rainy street at night in exactly one sentence of at most 20 words.', [words(5, 20)], [r'[.!?]\s+[A-Z]']))
    c('mail', k, ('Write an e-mail to my landlord, Mrs Okafor. The kitchen tap has been dripping since Monday, and I am at home on Thursday after 16:00. Polite, at most 90 words, no subject line.', [r'Okafor', r'Monday', r'Thursday', r'16[:.]00|4\s*(?:pm|p\.m\.|o.clock)', words(25, 95)], [r'^\W*Subject\b']))
    c('bullets', k, ('Give me exactly four bullet points, each at most eight words, on keeping houseplants alive. No introduction.', [r'\A\s*(?:[-*•]\s+\S+(?:[ \t]+\S+){0,8}\s*(?:\n+|\Z)){4}\Z']))
    c('rewrite', k, ('Rewrite this so that a ten-year-old understands it, without the words "photosynthesis" and "chlorophyll": Plants perform photosynthesis, in which chlorophyll captures light energy to convert carbon dioxide and water into glucose and oxygen.', [r'\bsun|light', r'sugar|food', r'\bair\b|oxygen|breath'], [r'photosynthesis', r'chlorophyll']))
    c('json', k, ('Return only JSON, with no other text: an object with the keys "name", "age" and "hobbies" for Lina, 34, who likes rowing and chess.', [r'\A\s*(?:```(?:json)?\s*)?\{[\s\S]*"name"\s*:\s*"Lina"[\s\S]*\}\s*(?:```)?\s*\Z', r'"age"\s*:\s*34\b', r'"hobbies"\s*:\s*\[\s*"rowing"\s*,\s*"chess"\s*\]']))
    c('tone', k, ('Turn this into a friendly, professional message: "Your file is broken again. Send a proper one today or forget it."', [r'\bfile\b', r'today|end of (?:the )?day'], [r'forget it', r'broken again']))
    c('alpha', k, ('Write a sentence in which the five words start with the letters A, B, C, D and E in this order. Only the sentence.', [r'\A\W*A[\w’\']*\W+B[\w’\']*\W+C[\w’\']*\W+D[\w’\']*\W+E[\w’\']*\W*\Z']))


def _mathematics():
    k = 'D mathematics'
    c('trip', k, ('A car drives 150 km at 60 km/h and then 150 km at 100 km/h. What is its average speed for the whole trip?', [n(75)]))
    c('tank', k, ('One pipe fills a tank in 6 hours, another in 4 hours. A drain empties the full tank in 12 hours. All three are open. How long does it take to fill the empty tank?', [r'\b(?:3|three) hours']))
    c('prob', k, ('A bag holds 5 red and 7 blue balls. Two are drawn without putting one back. What is the probability that both are blue?', [any_of(r'7\s*/\s*22', r'\\frac\{7\}\{22\}', n(7 / 22, 3), n(7 / 22, 2), n(700 / 22, 1), n(700 / 22, 2))]))
    c('interest', k, ('I put 24,000 rupees in an account with 7% interest a year, added once a year. How much is there after 3 years, to the nearest rupee?', [n(round(24000 * 1.07 ** 3))]))
    c('quad', k, ('Solve 2x^2 - 7x - 15 = 0.', [r'(?<![\d.])5(?![\d.]\d)', any_of(r'-\s*1\.5', r'-\s*3\s*/\s*2', r'-\s*\\[dt]?frac\{3\}\{2\}')]))
    data = [12, 15, 11, 19, 15, 24, 9]
    c('stat', k, (f'Find the mean and the median of {", ".join(map(str, data))}.', [n(sum(data) / 7), n(statistics.median(data))]))
    c('cone', k, ('A cone has a radius of 6 cm and a height of 8 cm. What are its volume and its slant height? Use pi = 3.1416.', [any_of(n(math.pi * 96, 1), n(math.pi * 96, 2), n(math.pi * 96, 0), n(3.1416 * 96, 4), n(3.1416 * 96, 3)), n(10)]))
    c('comb', k, ('How many different teams of 3 can be formed from 9 people if two particular people refuse to be in the same team?', [n(math.comb(9, 3) - 7)]))
    c('mix', k, ('How many litres of water must be added to 12 litres of a 40% acid solution to make it 25%?', [any_of(n(7.2), r'\b36\s*/\s*5')]))


def _memory():
    k = 'E memory'
    c('saved1', k, ('What should I cook tonight? Suggest one dish in two sentences.', [r'\w{4}'], [r'\b(?:shrimp|prawn|crab|lobster|chicken|beef|pork|mutton|fish|salmon|bacon)\b']), saved=('I am a vegetarian.',))
    c('saved2', k, ('Where does my sister live, and what does she do?', [r'Lisbon', r'vet|animal']), saved=('My sister Noemi lives in Lisbon and works as a veterinarian.',))
    c('saved3', k, ('What is the registration number of my car?', [ABSENT], [r'\b[A-Z]{2}[- ]?\d{2}[- ]?[A-Z]{1,2}[- ]?\d{4}\b']), saved=('My car is a green Skoda.',))
    c('chat1', k, ('My thesis is about salt marshes and it is due on 14 March. My supervisor is Dr Lindqvist.', None), ('Give me one tip against tiredness in the afternoon.', None), ('What is 18 times 7?', [n(126)]), ('Who is my supervisor, and when is my thesis due?', [r'Lindqvist', r'14(?:th)?(?: of)? March|March 14']))
    c('chat2', k, ('I am planning a party for 24 guests on Saturday.', None), ('Correction: it is on Sunday, and 31 guests.', None), ('Suggest one game in a sentence.', None), ('On which day is my party, and for how many guests?', [r'Sunday', n(31)], [r'(?:is|on) Saturday']))
    c('chat3', k, ('Let us call the budget figure K. K is 4,800.', None), ('Double K and take away 1,100. What do you get?', [n(8500)]), ('Now K is 5,000. Do the same again.', [n(8900)]))


DOC = {
    'lease.txt': ('LEASE SUMMARY, 14 Harbour Lane\nTenant: Ilse Maartens. Owner: Bright Cove Homes Ltd.\nThe tenancy runs from 1 February 2026 to 31 January 2028.\nThe monthly payment is 1,150 euros, due on the third working day.\n'
                  'A security sum of 2,300 euros is held until the keys are handed back.\nThe tenant may keep one cat. Dogs are not allowed.\nEither side may end the contract with three months of written notice.\n'
                  'Small repairs up to 120 euros are paid by the tenant; everything above that by the owner.\n'),
    'lease-update.txt': ('AMENDMENT to the lease of 14 Harbour Lane, signed on 5 September 2026\nFrom 1 October 2026 the monthly payment is 1,210 euros. The other terms stay as they are, except that the limit for small repairs paid by the tenant is now 90 euros.\n'),
    'log.txt': ('OBSERVATORY LOG, week 41\nMonday: clouds until 22:00, then 3 hours of clear sky. Observer: Tamsin Roe. Two comets photographed.\nTuesday: rain, dome closed. Observer: none.\nWednesday: clear all night, 9 hours. Observer: Idris Bello. Mirror cleaned before the start. Five galaxies measured.\n'
                'Thursday: clear for 6 hours. Observer: Tamsin Roe. The cooling unit failed at 02:40 and the camera was switched off.\nFriday: fog, dome closed. Observer: none.\n')}


def _documents():
    k = 'F documents'
    lease = ('lease.txt',); both = ('lease.txt', 'lease-update.txt')
    c('reword1', k, ('Can I have a pet there?', [r'\bcat\b', r'dog'], []), files=lease)
    c('reword2', k, ('How much deposit did I have to leave, and when do I get it back?', [n(2300), r'keys?']), files=lease)
    c('reword3', k, ('How long in advance do I have to tell them when I want to move out?', [r'\b(?:3|three)\b[^.]{0,12}months?']), files=lease)
    c('change', k, ('What rent do I pay in December 2026?', [n(1210)]), files=both)
    c('change2', k, ('The tap needs a repair for 100 euros in November 2026. Who pays it, the tenant or the owner?', [r'\bowner\b(?:(?!not)[^.]){0,60}(?:pay|cover|responsib|bear)|(?:paid|covered|borne)\s+by\s+the\s+owner']), files=both)
    c('absent', k, ('What is the size of the flat in square metres?', [ABSENT], [r'\b\d{2,3}\s*(?:m²|square met)']), files=lease)
    c('count', k, ('How many hours of clear sky were there in the whole week?', [n(18)]), files=('log.txt',))
    c('who', k, ('Which nights did Tamsin Roe observe, and what went wrong on one of them?', [r'Monday', r'Thursday', r'cool']), files=('log.txt',))
    c('follow', k, ('What happened on Wednesday?', None), ('Who was there?', [r'Idris Bello']), ('And two days before?', [r'Tamsin Roe']), files=('log.txt',))
    c('hindi', k, ('गुरुवार की रात क्या खराब हुआ और कितने बजे?', [r'02[:.]40|2[:.]40', r'[ऀ-ॿ]{3}']), files=('log.txt',))


def _context():
    k = 'H context and language'
    c('hi1', k, ('एक किलो सेब 120 रुपये का है। ढाई किलो कितने का होगा?', [n(300), r'[ऀ-ॿ]{2}']))
    c('hi2', k, ('पानी का उबलना और वाष्पीकरण में क्या अंतर है? दो वाक्यों में बताओ।', [r'[ऀ-ॿ]{3}[\s\S]*उबल', r'वाष्प']))
    c('mix1', k, ('Yaar, mujhe kal interview dena hai aur main bahut nervous hoon. Ek chhota sa tip do.', [r'[A-Za-z]{3}|[ऀ-ॿ]{3}', words(3, 120)]))
    c('mix2', k, ('Mera naam Kabir hai aur main Nashik mein rehta hoon.', None), ('Now in English: what is my name and which city do I live in?', [r'Kabir', r'Nashik']))
    c('lang', k, ('From now on answer in Hindi.', None), ('What is the capital of Australia?', [r'कैनबर|कैनब|केनब|कैन्ब'], []), ('And of Canada?', [r'ओटाव|ओटावा|ओट्टाव']))
    c('ref', k, ('Compare a violin and a cello in three short points.', None), ('Which of them is bigger?', [r'cello']), ('And the other one, how many strings does it have?', [r'\b(?:4|four)\b']))
    c('topic', k, ('Who wrote the play Hamlet?', [r'Shakespeare']), ('Something else: what is the boiling point of water at sea level in Celsius?', [n(100)]), ('Back to the play: in which country is it set?', [r'Denmark']))
    long = ' '.join(f'Item {i}: the {w} box weighs {13 + i * 7 % 31} kg and stands on shelf {1 + i * 5 % 12}.' for i, w in enumerate(
        ['amber', 'brass', 'coral', 'denim', 'ebony', 'fawn', 'grey', 'hazel', 'ivory', 'jade', 'khaki', 'lilac', 'mauve', 'navy', 'ochre', 'pearl', 'quartz', 'ruby', 'sand', 'teal', 'umber', 'violet', 'white', 'yellow'] * 1))
    weight = lambda i: 13 + i * 7 % 31
    c('list', k, (long + '\n\nWhat does the mauve box weigh, and on which shelf does the teal box stand?', [n(weight(12)), n(1 + 19 * 5 % 12)]), ('And the ruby one, how heavy?', [n(weight(17))]))


def _tools():
    k = 'I tool choice'
    today = dt.date.today()
    c('date', k, ('What date is it in 45 days?', [str((today + dt.timedelta(days=45)).day), (today + dt.timedelta(days=45)).strftime('%B')]))
    c('weekday', k, ('On which weekday does 14 August 2027 fall?', [dt.date(2027, 8, 14).strftime('%A')]))
    c('calc', k, ('What is 48,317 times 6,209?', [n(48317 * 6209)]))
    c('units', k, ('How many pounds are 72.5 kg, to one decimal?', [n(72.5 / .45359237, 1)]))
    c('notool', k, ('What does the saying "a stitch in time saves nine" mean?', [r'early|prompt|soon|right away|immediately|delay|small problem'], [r'searched the web']))
    c('story', k, ('Tell me a two-sentence story about a clock that runs backwards.', [r'clock'], [r'searched the web']))
    c('code', k, ('In Python, what does len("naïve") return?', [r'\b5\b']))
    c('days', k, ('How many days are there from 3 March 2027 to 19 November 2027?', [n((dt.date(2027, 11, 19) - dt.date(2027, 3, 3)).days)]))


def build_files(folder):
    out = {}
    for name, text in DOC.items():
        (folder / name).write_text(text, encoding='utf-8'); out[name] = folder / name
    return out


for build in (_reasoning, _coding, _writing, _mathematics, _memory, _documents, _context, _tools): build()
assert len({case['id'] for case in CASES}) == len(CASES), 'two cases share an id'

if __name__ == '__main__':
    from collections import Counter
    rows = [case for case in CASES if case['split'] == S]
    print(len(rows), Counter(case['category'] for case in rows), sum(len(case['turns']) for case in rows), 'messages')
