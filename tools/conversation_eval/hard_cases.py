"""Hard benchmark cases (2026-12-03). Expected answers are computed here by code, never typed from memory, except the
`rubric` and science cases, whose accepted patterns are stated openly.

split: 'dev' may be looked at while the app is being changed; 'holdout' is only ever scored.
kind:  number | text | code | rubric.   level: 1 (moderate) .. 3 (hard).
"""
from __future__ import annotations

import datetime as dt
import heapq
import io
import itertools as it
import math
import random
from contextlib import redirect_stdout
from fractions import Fraction as F

CASES = []
END_NUMBER = "\n\nFinish with one line in the form 'Answer: <number>'."
END_TEXT = "\n\nFinish with one line in the form 'Answer: <answer>'."


def add(cid, split, category, level, kind, prompt, **spec):
    CASES.append(dict(id=cid, split=split, category=category, level=level, kind=kind, prompt=prompt, **spec))


def num(cid, split, category, level, prompt, value, tol=0.0):
    add(cid, split, category, level, 'number', prompt + END_NUMBER, answer=float(value), tolerance=tol)


def txt(cid, split, category, level, prompt, *accepted):
    add(cid, split, category, level, 'text', prompt + END_TEXT, accepted=[str(a) for a in accepted])


def rub(cid, split, category, level, prompt, must=(), avoid=(), uncertain=False, words=None):
    add(cid, split, category, level, 'rubric', prompt, must=list(must), avoid=list(avoid), uncertain=uncertain, max_words=words)


def code(cid, split, category, level, prompt, function, tests):
    add(cid, split, category, level, 'code', prompt, function=function, tests=tests)


# ---------------------------------------------------------------------------------------------- mathematics
def _count(lo, hi, test): return sum(1 for n in range(lo, hi + 1) if test(n))


num('math-div', 'dev', 'math', 1, 'How many integers from 1 to 1000 are divisible by 3 or 5 but not by 7?',
    _count(1, 1000, lambda n: (n % 3 == 0 or n % 5 == 0) and n % 7))
num('math-div2', 'holdout', 'math', 1, 'How many integers from 1 to 2000 are divisible by 4 or 6 but not by 9?',
    _count(1, 2000, lambda n: (n % 4 == 0 or n % 6 == 0) and n % 9))
num('math-digits', 'dev', 'math', 2, 'How many four-digit numbers have four different digits that add up to 10?',
    _count(1000, 9999, lambda n: len(set(str(n))) == 4 and sum(map(int, str(n))) == 10))
num('math-digits2', 'holdout', 'math', 2, 'How many three-digit numbers have digits that add up to 12 and are even?',
    _count(100, 999, lambda n: sum(map(int, str(n))) == 12 and n % 2 == 0))


def _zeros(n): return sum(n // 5 ** k for k in range(1, 12))


num('math-zeros', 'dev', 'math', 2, 'What is the smallest positive integer n such that n! (n factorial) ends with at least 75 zeros?',
    next(n for n in it.count(1) if _zeros(n) >= 75))
num('math-zeros2', 'holdout', 'math', 2, 'What is the smallest positive integer n such that n! (n factorial) ends with at least 130 zeros?',
    next(n for n in it.count(1) if _zeros(n) >= 130))
num('math-rolls', 'dev', 'math', 2, 'A fair six-sided die is rolled until two sixes appear in a row. What is the expected number of rolls?', 6 + 36)
num('math-flips', 'holdout', 'math', 2, 'A fair coin is flipped until three heads appear in a row. What is the expected number of flips?', 2 + 4 + 8)
num('math-modpow', 'dev', 'math', 1, 'What is the remainder when 7^222 is divided by 13?', pow(7, 222, 13))
num('math-modpow2', 'holdout', 'math', 1, 'What is the remainder when 3^341 is divided by 17?', pow(3, 341, 17))
num('math-pipes', 'dev', 'math', 2, 'Pipe A fills a tank in 6 hours and pipe B fills it in 9 hours. Both are opened together on an empty tank. '
    'After 2 hours a leak starts that alone would empty a full tank in 18 hours. How many hours after the pipes were opened is the tank full?',
    2 + (1 - 2 * (F(1, 6) + F(1, 9))) / (F(1, 6) + F(1, 9) - F(1, 18)))
num('math-pipes2', 'holdout', 'math', 2, 'Pump A empties a pool in 10 hours and pump B empties it in 15 hours. Pump A starts alone on a full pool; '
    'B joins after 2 hours, and at the same moment rain starts that alone would fill an empty pool in 30 hours. How many hours after pump A started is the pool empty?',
    2 + (1 - F(2, 10)) / (F(1, 10) + F(1, 15) - F(1, 30)))
num('math-milk', 'dev', 'math', 2, 'A can holds 80 litres of milk. 8 litres are drawn off and replaced with water, and this is done three times in total, '
    'mixing well each time. How many litres of milk are left? Give two decimals.', 80 * F(9, 10) ** 3, 0.005)
num('math-milk2', 'holdout', 'math', 2, 'A tank holds 50 litres of juice. 5 litres are drawn off and replaced with water, then 10 litres of the mixture are '
    'drawn off and replaced with water. How many litres of juice are left?', 50 * F(9, 10) * F(8, 10), 0.005)


def _tile(n):
    a, b = 1, 1
    for _ in range(n - 1): a, b = b, b + 2 * a
    return b


def _stairs(n):
    a = [1, 1, 2]
    while len(a) <= n: a.append(a[-1] + a[-2] + a[-3])
    return a[n]


num('math-tiles', 'dev', 'math', 3, 'In how many ways can a 2 by 10 rectangle be completely tiled with 1 by 2 dominoes (either direction) and 2 by 2 squares?', _tile(10))
num('math-stairs', 'holdout', 'math', 2, 'You climb a staircase of 12 steps taking 1, 2 or 3 steps at a time. In how many different ways can you reach the top?', _stairs(12))


def _paths(n, blocked):
    ways = {(0, 0): 1}
    for x in range(n + 1):
        for y in range(n + 1):
            if (x, y) != (0, 0): ways[x, y] = 0 if (x, y) in blocked else ways.get((x - 1, y), 0) + ways.get((x, y - 1), 0)
    return ways[n, n]


num('math-grid', 'dev', 'math', 2, 'On a grid you walk from (0,0) to (6,6) moving only right or up one unit at a time. How many paths do not pass through the point (3,3)?', _paths(6, {(3, 3)}))
num('math-grid2', 'holdout', 'math', 3, 'On a grid you walk from (0,0) to (5,5) moving only right or up one unit at a time. How many paths pass through neither (2,2) nor (3,4)?', _paths(5, {(2, 2), (3, 4)}))


def _change(total, coins):
    ways = [1] + [0] * total
    for c in coins:
        for s in range(c, total + 1): ways[s] += ways[s - c]
    return ways[total]


num('math-coins', 'dev', 'math', 3, 'In how many ways can you make 100 rupees using only 5, 10, 20 and 50 rupee notes and coins (any number of each, order does not matter)?', _change(100, (5, 10, 20, 50)))
num('math-coins2', 'holdout', 'math', 3, 'In how many ways can you make 60 cents using only 1, 5, 10 and 25 cent coins (any number of each, order does not matter)?', _change(60, (1, 5, 10, 25)))


def _fixed(n, k): return sum(1 for p in it.permutations(range(n)) if sum(p[i] == i for i in range(n)) == k)


num('math-letters', 'dev', 'math', 2, 'Seven letters are put at random into seven addressed envelopes, one per envelope. In how many arrangements are exactly two letters in their correct envelope?', _fixed(7, 2))
num('math-letters2', 'holdout', 'math', 2, 'Six people each take a random hat from the six hats they arrived with. In how many arrangements does exactly one person get their own hat?', _fixed(6, 1))


def _bayes(prior, sens, spec, n):
    a, b = prior * sens ** n, (1 - prior) * (1 - spec) ** n
    return 100 * a / (a + b)


num('math-bayes', 'dev', 'math', 2, 'A disease affects 0.5% of people. A test is 95% sensitive and 90% specific. Someone tests positive twice, and the two results are '
    'independent given their true state. What is the probability, in percent to one decimal, that they have the disease?', _bayes(.005, .95, .90, 2), 0.06)
num('math-bayes2', 'holdout', 'math', 2, 'Machine A makes 60% of parts with 2% defective, machine B makes 30% with 3% defective, and machine C makes 10% with 8% defective. '
    'A random part is defective. What is the probability, in percent to one decimal, that machine C made it?', 100 * .1 * .08 / (.6 * .02 + .3 * .03 + .1 * .08), 0.06)


def _clock(h, m):
    a = abs(30 * (h % 12) + m / 2 - 6 * m)
    return min(a, 360 - a)


num('math-clock', 'dev', 'math', 1, 'What is the smaller angle, in degrees, between the hour and minute hands of a clock at 7:38?', _clock(7, 38))
num('math-clock2', 'holdout', 'math', 1, 'What is the smaller angle, in degrees, between the hour and minute hands of a clock at 10:14?', _clock(10, 14))
num('math-workers', 'dev', 'math', 2, '12 workers can finish a job in 15 days. They work together for 5 days, then 3 leave. After 4 more days, 5 new equally fast workers join. '
    'How many days in total does the job take, counted from the start? Give two decimals if it is not whole.', 9 + F(180 - 60 - 36, 14), 0.006)
num('math-workers2', 'holdout', 'math', 2, '10 machines can finish an order in 18 days. After 6 days, 2 machines break down. After 5 more days, 4 identical machines are added. '
    'How many days in total does the order take, counted from the start? Give two decimals if it is not whole.', 11 + F(180 - 60 - 40, 12), 0.006)
num('math-sols', 'dev', 'math', 3, 'How many integer solutions does x + y + z = 20 have with 0 <= x <= 7, y >= 2 and z >= 3?',
    sum(1 for x in range(8) for y in range(2, 21) if 20 - x - y >= 3))
num('math-sols2', 'holdout', 'math', 3, 'How many integer solutions does a + b + c + d = 15 have with every variable at least 1 and none above 6?',
    sum(1 for t in it.product(range(1, 7), repeat=4) if sum(t) == 15))
num('math-crt', 'dev', 'math', 2, 'Find the smallest positive integer that leaves remainder 3 when divided by 4, remainder 4 when divided by 5, and is divisible by 7.',
    next(n for n in it.count(1) if n % 4 == 3 and n % 5 == 4 and n % 7 == 0))
num('math-crt2', 'holdout', 'math', 2, 'Find the smallest positive integer that leaves remainder 5 when divided by 8, remainder 7 when divided by 9, and is divisible by 11.',
    next(n for n in it.count(1) if n % 8 == 5 and n % 9 == 7 and n % 11 == 0))


def _loan(balance, rate, pay, years):
    for _ in range(years): balance = balance * (1 + rate) - pay
    return balance


num('math-loan', 'dev', 'math', 2, 'You borrow 200,000 at 9% interest added once a year. At the end of each year, after the interest is added, you repay 45,000. '
    'How much do you still owe right after the third repayment? Round to the nearest whole number.', round(_loan(200000, .09, 45000, 3)), 1)
num('math-loan2', 'holdout', 'math', 2, 'An account starts with 50,000 and earns 6% added once a year. At the end of each year, after the interest, you withdraw 8,000. '
    'How much is left right after the fourth withdrawal? Round to the nearest whole number.', round(_loan(50000, .06, 8000, 4)), 1)
num('math-speed', 'dev', 'math', 2, 'A car drives 120 km at 60 km/h, rests for 30 minutes, drives 90 km at 45 km/h, then returns the whole 210 km at 70 km/h without stopping. '
    'What is its average speed for the whole trip including the rest, in km/h to two decimals?', 420 / (2 + .5 + 2 + 3), 0.006)
num('math-speed2', 'holdout', 'math', 2, 'Two trains 180 m and 220 m long run on parallel tracks at 72 km/h and 54 km/h. How many more seconds do they need to pass each other completely '
    'when running in the same direction than when running in opposite directions? Give two decimals.', 400 / 5 - 400 / 35, 0.006)


# ---------------------------------------------------------------------------------------------- logic (every puzzle is solved exhaustively)
def _unique(solutions):
    found = set(solutions)
    assert len(found) == 1, (len(found), sorted(found)[:4])
    return found.pop()


def _order(names, *rules):
    """The one ordering of names that meets every rule; a rule takes p(name) -> position from 1."""
    return _unique(o for o in it.permutations(names) if all(r(lambda n, o=o: o.index(n) + 1) for r in rules))


_o = _order(('Asha', 'Bilal', 'Chen', 'Dana', 'Eli'), lambda p: p('Asha') < p('Chen'), lambda p: p('Bilal') == p('Dana') + 1,
            lambda p: p('Eli') == 3, lambda p: p('Asha') != 1)
txt('logic-queue', 'dev', 'logic', 2, 'Asha, Bilal, Chen, Dana and Eli stand in a queue. Asha is somewhere ahead of Chen, but she is not first. Bilal is directly behind Dana. '
    'Eli is third. Who is fourth in the queue?', _o[3])
_o = _order(('red', 'blue', 'green', 'white', 'black', 'gold'), lambda p: p('red') == p('blue') + 2, lambda p: p('green') > p('red'),
            lambda p: p('white') in (1, 6), lambda p: p('gold') < p('blue'), lambda p: p('white') > p('black'))
txt('logic-houses', 'holdout', 'logic', 3, 'Six houses in a row, numbered 1 to 6 from the left, are painted red, blue, green, white, black and gold. The red house is exactly two places to the '
    'right of the blue one. The green house is somewhere to the right of the red one. The white house is at one end of the row and somewhere to the right of the black one. '
    'The gold house is somewhere to the left of the blue one. What colour is house 3?', _o[2])


def _knights(n, says):
    return _unique(v for v in it.product((True, False), repeat=n) if all(v[i] == bool(s(v)) for i, s in says))


_k = _knights(3, [(0, lambda v: not v[1]), (1, lambda v: v[0] == v[2]), (2, lambda v: v[1])])
txt('logic-knights', 'dev', 'logic', 2, 'On an island every person is either a knight, who always tells the truth, or a knave, who always lies. Ana says: "Ben is a knave." '
    'Ben says: "Ana and Cleo are the same kind." Cleo says: "Ben is a knight." Name every knight, separated by commas.',
    ', '.join(n for n, v in zip(('Ana', 'Ben', 'Cleo'), _k) if v), ' and '.join(n for n, v in zip(('Ana', 'Ben', 'Cleo'), _k) if v))
_k = _knights(4, [(0, lambda v: not v[3]), (1, lambda v: v[0] and v[2]), (2, lambda v: sum(v) == 2), (3, lambda v: not v[1] and not v[2])])
num('logic-knights2', 'holdout', 'logic', 3, 'On an island every person is either a knight, who always tells the truth, or a knave, who always lies. Wes says: "Zoe is a knave." '
    'Xia says: "Wes and Yan are both knights." Yan says: "Exactly two of the four of us are knights." Zoe says: "Xia and Yan are both knaves." How many of the four are knights?', sum(_k))


def _statements(rule):
    """Self-consistent truth values for ten numbered statements; returns how many are true."""
    return _unique(sum(v) for v in it.product((True, False), repeat=10) if all(v[n - 1] == rule(n, v.count(False)) for n in range(1, 11)))


num('logic-truth', 'dev', 'logic', 2, 'A sheet of paper has ten numbered statements. Statement n says: "Exactly n of the statements on this sheet are false." How many of the ten statements are true?',
    _statements(lambda n, false: false == n))
num('logic-truth2', 'holdout', 'logic', 3, 'A sheet of paper has ten numbered statements. Statement n says: "At least n of the statements on this sheet are false." How many of the ten statements are true?',
    _statements(lambda n, false: false >= n))


def _weekday(y, m, d): return dt.date(y, m, d).strftime('%A')


assert _weekday(2027, 3, 1) == 'Monday' and _weekday(2028, 5, 10) == 'Wednesday'
txt('logic-day', 'dev', 'logic', 1, 'If 1 March 2027 is a Monday, what day of the week is 25 December 2027?', _weekday(2027, 12, 25))
txt('logic-day2', 'holdout', 'logic', 1, 'If 10 May 2028 is a Wednesday, what day of the week was 29 February 2028?', _weekday(2028, 2, 29))
_s = _unique(p for p in it.permutations(('tea', 'coffee', 'milk', 'juice'))
             if p[0] not in ('tea', 'milk') and p[1] not in ('coffee', 'juice') and p[2] == 'milk' and p[3] != 'coffee' and p[0] != 'juice')
txt('logic-drinks', 'dev', 'logic', 1, 'Ira, Jon, Kim and Lou each have a different drink: tea, coffee, milk or juice. Ira has neither tea nor milk nor juice. Jon has neither coffee nor juice. '
    'Kim has milk. Lou does not have coffee. What does Lou have?', _s[3])


def _jobs():
    people = ('Noor', 'Omar', 'Pia', 'Quin')
    for jobs in it.permutations(('chef', 'nurse', 'pilot', 'judge')):
        for city in it.permutations(('Rome', 'Oslo', 'Cairo', 'Lima')):
            j, c = dict(zip(people, jobs)), dict(zip(people, city))
            who = {v: k for k, v in j.items()}
            if c[who['pilot']] == 'Oslo' and c['Noor'] == 'Rome' and j['Omar'] == 'nurse' and c['Pia'] != 'Oslo' and c[who['chef']] == 'Lima':
                yield who['judge'], c['Omar'], who['pilot'], who['chef']


_j = _unique(_jobs())
_JOBS = ('Noor, Omar, Pia and Quin each have a different job (chef, nurse, pilot, judge) and live in different cities (Rome, Oslo, Cairo, Lima). The pilot lives in Oslo. '
         'Noor lives in Rome. Omar is the nurse. Pia does not live in Oslo. The chef lives in Lima. ')
txt('logic-jobs', 'holdout', 'logic', 2, _JOBS + 'In which city does Omar live?', _j[1])


def _marks(secret, guess):
    placed = sum(a == b for a, b in zip(secret, guess))
    return placed, sum(min(secret.count(d), guess.count(d)) for d in set(guess)) - placed


def _safe(feedback): return _unique(''.join(c) for c in it.product('0123456789', repeat=3) if all(_marks(''.join(c), g) == m for g, m in feedback))


_LOCK = 'A lock has a three-digit code. {}: one digit is correct and in the right place. {}: one digit is correct but in the wrong place. {}: two digits are correct but both are in the wrong place. {}: no digit is correct. {}: one digit is correct but in the wrong place. What is the code?'
for _cid, _split, _g in (('logic-lock', 'dev', ('682', '614', '206', '738', '780')), ('logic-lock2', 'holdout', ('291', '245', '463', '578', '569'))):
    txt(_cid, _split, 'logic', 2, _LOCK.format(*_g), _safe(list(zip(_g, ((1, 0), (0, 1), (0, 2), (0, 0), (0, 1))))))


def _bridge(times):
    """Cheapest crossing with one torch and at most two people at a time (exhaustive search)."""
    heap, seen = [(0, (1 << len(times)) - 1, 0)], set()
    while heap:
        cost, left, side = heapq.heappop(heap)
        if left == 0: return cost
        if (left, side) in seen: continue
        seen.add((left, side))
        here = [i for i in range(len(times)) if bool(left >> i & 1) == (side == 0)]
        for group in [(i,) for i in here] + list(it.combinations(here, 2)):
            heapq.heappush(heap, (cost + max(times[i] for i in group), left ^ sum(1 << i for i in group), 1 - side))


_BRIDGE = ("{} people must cross a bridge at night with one torch. At most two cross at a time, the torch must be carried on every crossing, and a pair walks at the slower person's speed. "
           'Alone they need {} minutes. What is the least total time in minutes to get everyone across?')
num('logic-bridge', 'dev', 'logic', 2, _BRIDGE.format('Four', '2, 3, 8 and 11'), _bridge((2, 3, 8, 11)))
num('logic-bridge2', 'holdout', 'logic', 3, _BRIDGE.format('Five', '1, 3, 6, 8 and 12'), _bridge((1, 3, 6, 8, 12)))


def _makespan(order):
    a = b = 0
    for first, second in order:
        a += first
        b = max(a, b) + second
    return b


num('logic-flow', 'dev', 'logic', 3, 'Five parts must each go through machine A and then machine B; each machine handles one part at a time. Times in minutes (A, B): P1 (4, 5), P2 (4, 1), P3 (10, 4), P4 (6, 10), P5 (2, 3). '
    'What is the shortest possible time in minutes to finish all five parts?', min(map(_makespan, it.permutations([(4, 5), (4, 1), (10, 4), (6, 10), (2, 3)]))))
num('logic-flow2', 'holdout', 'logic', 3, 'Five cakes must each be baked in one oven and then iced by one person; the oven takes one cake at a time and the icer ices one cake at a time. Times in minutes (bake, ice): '
    'C1 (30, 20), C2 (15, 35), C3 (25, 10), C4 (10, 25), C5 (40, 30). What is the shortest possible time in minutes to finish all five cakes?',
    min(map(_makespan, it.permutations([(30, 20), (15, 35), (25, 10), (10, 25), (40, 30)]))))


def _certain(stock, good):
    """Fewest items to draw so that every possible draw of that size is good."""
    draws = list(it.product(*(range(n + 1) for n in stock)))
    return next(k for k in range(1, sum(stock) + 1) if all(good(t) for t in draws if sum(t) == k))


num('logic-balls', 'dev', 'logic', 1, 'A bag holds 9 red, 7 green, 5 yellow and 3 blue balls. How many balls must you take without looking to be certain of having at least 4 balls of one colour?', _certain((9, 7, 5, 3), lambda t: max(t) >= 4))
num('logic-socks', 'holdout', 'logic', 1, 'A drawer holds 10 black, 8 blue, 6 grey and 1 red sock, all mixed. It is dark. How many socks must you take to be certain of having two matching pairs (two pairs, which may be the same colour or different colours)?',
    _certain((10, 8, 6, 1), lambda t: sum(v // 2 for v in t) >= 2))

# ---------------------------------------------------------------------------------------------- coding
PY = ' Reply with Python code using only the standard library.'
code('code-intervals', 'dev', 'coding', 2, 'Write a Python function free_slots(busy, start, end) that takes a list of (start, end) integer busy intervals, possibly unsorted and overlapping, and returns the sorted list of free '
     '(start, end) tuples inside [start, end]. Leave out empty slots. Busy intervals may reach outside the range.' + PY, 'free_slots',
     ['free_slots([(3,5),(1,2)],0,6)==[(0,1),(2,3),(5,6)]', 'free_slots([],0,4)==[(0,4)]', 'free_slots([(0,4)],0,4)==[]', 'free_slots([(1,6),(2,3),(6,8)],0,10)==[(0,1),(8,10)]',
      'free_slots([(-5,2),(9,20)],0,10)==[(2,9)]', 'free_slots([(-9,-3),(12,15)],0,10)==[(0,10)]'])
code('code-window', 'holdout', 'coding', 2, 'Write a Python function recent_counts(events, window) where events is a list of (time, key) pairs sorted by time. Return a list with, for each event, how many events with the same key happened in the '
     'last `window` time units up to and including it (an event exactly `window` earlier does not count).' + PY, 'recent_counts',
     ["recent_counts([(1,'a'),(2,'a'),(3,'b'),(5,'a')],4)==[1,2,1,2]", "recent_counts([],3)==[]", "recent_counts([(1,'x'),(1,'x'),(1,'x')],1)==[1,2,3]", "recent_counts([(0,'a'),(10,'a')],10)==[1,1]", "recent_counts([(0,'a'),(9,'a')],10)==[1,2]"])
code('code-roman', 'dev', 'coding', 1, 'Write a Python function roman_to_int(s) that converts a Roman numeral to an integer and returns None when the numeral is empty or not written in standard form (for example "IIII", "IC" and "VX" are not valid).' + PY, 'roman_to_int',
     ["roman_to_int('XIV')==14", "roman_to_int('MCMXCIV')==1994", "roman_to_int('IIII') is None", "roman_to_int('IC') is None", "roman_to_int('VX') is None", "roman_to_int('') is None", "roman_to_int('CDXLIV')==444", "roman_to_int('IXC') is None"])
code('code-version', 'holdout', 'coding', 2, 'Write a Python function compare_versions(a, b) that returns -1, 0 or 1 for semantic versions such as "1.2.10" and "1.2.0-beta.2". Numbers compare numerically, missing trailing parts count as 0, '
     'a pre-release is lower than its release, and pre-release parts split on dots compare numerically when both are numbers, otherwise a number is lower than text and text compares alphabetically; a shorter pre-release that is a prefix of a longer one is lower.' + PY, 'compare_versions',
     ["compare_versions('1.2.10','1.2.9')==1", "compare_versions('1.2','1.2.0')==0", "compare_versions('1.0.0-beta','1.0.0')==-1", "compare_versions('1.0.0-beta.2','1.0.0-beta.11')==-1",
      "compare_versions('1.0.0-1','1.0.0-alpha')==-1", "compare_versions('1.0.0-alpha','1.0.0-alpha.1')==-1", "compare_versions('2.0','2.0')==0"])
code('code-topo', 'dev', 'coding', 2, 'Write a Python function build_order(deps) where deps maps a task name to the list of tasks it needs first. Return a list of all tasks (including ones only mentioned as needs) so that every task comes after its needs; '
     'whenever several tasks are ready, take the alphabetically smallest one next. Return None if there is a cycle.' + PY, 'build_order',
     ["build_order({'app':['lib','css'],'lib':['core']})==['core','css','lib','app']", "build_order({'a':['b'],'b':['a']}) is None", "build_order({})==[]", "build_order({'b':[],'a':[]})==['a','b']", "build_order({'a':['a']}) is None", "build_order({'z':['m'],'a':['z']})==['m','z','a']"])
code('code-csv', 'holdout', 'coding', 2, 'Write a Python function parse_line(line) that splits one CSV line into a list of fields without using the csv module. Fields may be wrapped in double quotes, quoted fields may contain commas, and "" inside a quoted field means one double quote. Keep spaces as they are.' + PY, 'parse_line',
     ["parse_line('a,b,c')==['a','b','c']", "parse_line('\"a,b\",c')==['a,b','c']", "parse_line('\"he said \"\"hi\"\"\",2')==['he said \"hi\"','2']", "parse_line('')==['']", "parse_line('a,,')==['a','','']", "parse_line('\"\",x')==['','x']", "parse_line(' a , b')==[' a ',' b']"])
code('code-calc', 'dev', 'coding', 3, 'Write a Python function calc(expr) that evaluates an arithmetic string with integers, + - * / ( ) and unary minus, normal precedence, true division, and spaces anywhere. Do not use eval, exec, compile or ast.' + PY, 'calc',
     ["calc('2+3*4')==14", "calc('-(2+3)*2')==-10", "calc('10/4')==2.5", "calc(' 2 * ( 3 - -1 ) ')==8", "calc('8-3-2')==3", "calc('--3')==3", "calc('2*-3')==-6", "calc('16/4/2')==2"])
code('code-justify', 'holdout', 'coding', 2, 'Write a Python function justify(words, width) that returns lines of text fully justified to `width`: pack as many words as fit on each line, spread extra spaces as evenly as possible with the left gaps getting more, '
     'and left-justify the last line and any line with one word, padded with spaces to `width`.' + PY, 'justify',
     ["justify(['This','is','an','example','of','text','justification.'],16)==['This    is    an','example  of text','justification.  ']", "justify(['a'],3)==['a  ']", "justify([],5)==[]", "justify(['ab','cd','ef'],5)==['ab cd','ef   ']",
      "justify(['what','must','be','acknowledgment','shall','be'],16)==['what   must   be','acknowledgment  ','shall be        ']"])
code('code-fix', 'dev', 'coding', 2, 'This Python function should return the length of the longest run of consecutive integers in an unsorted list, but it is wrong for some inputs. Return a corrected version with the same name.\n\n'
     '```python\ndef longest_run(nums):\n    nums = sorted(nums)\n    best = cur = 1\n    for i in range(1, len(nums)):\n        if nums[i] == nums[i-1] + 1:\n            cur += 1\n        else:\n            cur = 1\n        best = max(best, cur)\n    return best\n```', 'longest_run',
     ['longest_run([])==0', 'longest_run([1,2,2,3])==3', 'longest_run([100,4,200,1,3,2])==4', 'longest_run([5])==1', 'longest_run([1,1,1])==1', 'longest_run([0,-1,1])==3'])
code('code-fix2', 'holdout', 'coding', 2, 'This Python function should return the index of the first element that is greater than or equal to target in a sorted list (or len(a) if there is none), but it is wrong for some inputs. Return a corrected version with the same name.\n\n'
     '```python\ndef lower_bound(a, target):\n    lo, hi = 0, len(a) - 1\n    while lo < hi:\n        mid = (lo + hi) // 2\n        if a[mid] <= target:\n            lo = mid + 1\n        else:\n            hi = mid\n    return lo\n```', 'lower_bound',
     ['lower_bound([],3)==0', 'lower_bound([1,3,3,5],3)==1', 'lower_bound([1,3,5],6)==3', 'lower_bound([1,3,5],0)==0', 'lower_bound([2],2)==0', 'lower_bound([1,2,2,2,4],2)==1', 'lower_bound([1,3,5],4)==2'])


def prints(cid, split, level, source):
    out = io.StringIO()
    with redirect_stdout(out): exec(source, {})  # our own fixed snippets below, run only to derive the expected output
    result = out.getvalue().strip()
    assert result and '\n' not in result
    txt(cid, split, 'coding', level, f'What exactly does this Python 3 program print?\n\n```python\n{source}\n```', result)


prints('code-out-gen', 'dev', 2, 'def g():\n    x = yield 1\n    while x:\n        x = yield x * 2\n    yield 99\n\na = g()\nprint(next(a), a.send(3), a.send(5), a.send(0))')
prints('code-out-def', 'holdout', 2, 'def add(item, bag=[]):\n    bag.append(item)\n    return bag\n\na = add(1)\nb = add(2, [])\nc = add(3)\nprint(a, b, c, a is c)')
prints('code-out-close', 'dev', 2, 'fs = [lambda x, n=i: x + n if i % 2 else x * n for i in range(4)]\nprint([f(10) for f in fs])')
prints('code-out-slice', 'holdout', 2, 's = list(range(10))\ns[2:8:2] = [0, 0, 0]\ndel s[-3:]\ns[1:1] = [7, 7]\nprint(s, len(s))')
prints('code-out-mro', 'dev', 3, "class A:\n    def f(self): return 'A'\nclass B(A):\n    def f(self): return 'B' + super().f()\nclass C(A):\n    def f(self): return 'C' + super().f()\nclass D(B, C):\n    def f(self): return 'D' + super().f()\nprint(D().f(), C().f())")
prints('code-out-try', 'holdout', 2, "def f(n):\n    try:\n        if n: return 'a' + str(10 // (n - 1))\n        return 'b'\n    except ZeroDivisionError:\n        return 'c'\n    finally:\n        if n == 3: return 'd'\nprint(f(0), f(1), f(2), f(3))")


# ---------------------------------------------------------------------------------------------- tables, dates and exact arithmetic
def _table(seed, rows=14):
    r = random.Random(seed)
    data = [(i + 1, r.choice(('North', 'South', 'East', 'West')), r.choice(('lamp', 'desk', 'chair', 'shelf')), r.randint(2, 30), r.choice((120, 250, 399, 575)), r.choice((0, 0, 5, 10))) for i in range(rows)]
    return data, 'order,region,item,quantity,unit_price,discount_percent\n' + '\n'.join(','.join(map(str, d)) for d in data)


def _value(row): return F(row[3] * row[4] * (100 - row[5]), 100)


_d, _t = _table(11)
num('data-region', 'dev', 'data', 2, f'Here are sales orders as CSV:\n\n{_t}\n\nAfter discounts, what is the total revenue of the North region? Give two decimals if needed.', sum(_value(x) for x in _d if x[1] == 'North'), 0.01)
_by = {i: sum(x[3] for x in _d if x[2] == i) for i in {x[2] for x in _d}}
assert sorted(_by.values())[-1] != sorted(_by.values())[-2]
txt('data-item', 'dev', 'data', 2, f'Here are sales orders as CSV:\n\n{_t}\n\nWhich item sold the most units in total?', max(_by, key=_by.get))
_d, _t = _table(29)
num('data-region2', 'holdout', 'data', 2, f'Here are sales orders as CSV:\n\n{_t}\n\nAfter discounts, what is the total revenue of all chair and desk orders together? Give two decimals if needed.', sum(_value(x) for x in _d if x[2] in ('chair', 'desk')), 0.01)
num('data-count', 'holdout', 'data', 2, f'Here are sales orders as CSV:\n\n{_t}\n\nHow many orders have a value after discount above 3000?', sum(1 for x in _d if _value(x) > 3000))
num('date-between', 'dev', 'data', 1, 'How many days are there from 17 August 2025 to 5 March 2028, not counting the first day but counting the last?', (dt.date(2028, 3, 5) - dt.date(2025, 8, 17)).days)
num('date-work', 'holdout', 'data', 2, 'Counting only Monday to Friday and ignoring holidays, how many working days are there from 3 February 2027 to 18 March 2027, including both dates?',
    sum(1 for k in range((dt.date(2027, 3, 18) - dt.date(2027, 2, 3)).days + 1) if (dt.date(2027, 2, 3) + dt.timedelta(days=k)).weekday() < 5))
num('num-big', 'dev', 'data', 1, 'What is 48,679 multiplied by 7,385?', 48679 * 7385)
num('num-big2', 'holdout', 'data', 1, 'What is 93,127 multiplied by 6,489, minus 1,234,567?', 93127 * 6489 - 1234567)
num('num-primes', 'dev', 'data', 2, 'What is the sum of all prime numbers between 100 and 150?', sum(n for n in range(100, 151) if all(n % k for k in range(2, 13))))
num('num-digitsum', 'holdout', 'data', 2, 'What is the sum of the digits of 2^64?', sum(map(int, str(2 ** 64))))
_v = [23.4, 19.8, 25.1, 30.2, 21.7, 28.9, 24.4, 26.5]
_m = sum(_v) / 8
num('num-sd', 'dev', 'data', 2, f'What is the sample standard deviation (n-1) of {", ".join(map(str, _v))}? Give three decimals.', math.sqrt(sum((x - _m) ** 2 for x in _v) / 7), 0.0011)
num('num-median', 'holdout', 'data', 2, f'For the values {", ".join(map(str, _v))}, what is the mean minus the median? Give three decimals.', _m - (sorted(_v)[3] + sorted(_v)[4]) / 2, 0.0011)

# ---------------------------------------------------------------------------------------------- documents (evidence spread over distant sections)
_FILL = ('Regular inspections were carried out by the site team and no unusual wear was reported in this period.', 'Visitors are asked to sign in at the front desk and to keep to the marked paths.',
         'The canteen menu was updated after the spring survey, with more vegetarian dishes on weekdays.', 'Staff training covered lifting, first aid and the new booking system.',
         'Minor paint work was done on the south wall and the handrails were cleaned.', 'Feedback forms are read every month and answered within ten working days.',
         'The old noticeboard was replaced and the lost property box was moved to reception.', 'Waste was sorted into paper, glass, metal and general bins as in earlier years.')


def _report(seed, facts, sections=16, filler=5):
    """A long report: `facts` maps a section number to the sentence hidden in it."""
    r = random.Random(seed)
    out = []
    for n in range(1, sections + 1):
        lines = r.sample(_FILL, filler)
        if n in facts: lines.insert(r.randint(1, filler - 1), facts[n])
        out.append(f'Section {n}. {r.choice(("Operations", "Site notes", "Review", "Planning", "Maintenance"))}\n' + ' '.join(lines))
    return 'Read this report and answer the question at the end using only the report.\n\n' + '\n\n'.join(out) + '\n\nQuestion: '


num('doc-budget', 'dev', 'document', 2, _report(1, {2: 'The Harwick depot was given a yearly budget of 84,000 euros.', 7: 'In May, a quarter of the Harwick depot budget was moved to the Lindell depot.',
    12: 'In September the Harwick depot received an extra grant of 6,500 euros.', 15: 'The Lindell depot budget was cut by 10 percent in October.'}) + 'After all the changes in the report, what is the Harwick depot budget in euros?', 84000 * .75 + 6500)
num('doc-pump', 'holdout', 'document', 2, _report(2, {3: 'Pump 4 was installed in 2011 and is expected to last 14 years.', 6: 'Pump 7 was installed three years after pump 4.', 10: 'Pump 7 is expected to last five years less than pump 4.',
    14: 'Pump 9 was installed in 2016 and is expected to last 8 years.'}) + 'In which year does pump 7 reach the end of its expected life?', 2011 + 3 + 14 - 5)
txt('doc-deputy', 'dev', 'document', 2, _report(3, {2: 'Dr. Vance is responsible for the cold room.', 5: 'The cold room alarm must be answered by the person responsible for the room, or by their deputy on weekends.', 9: 'The deputy of Dr. Vance is Ms. Oduya.',
    13: 'From 1 June, Mr. Feld replaces Ms. Oduya as deputy.'}) + 'Who must answer a cold room alarm on a Sunday in July?', 'Mr. Feld', 'Feld')
num('doc-permit', 'holdout', 'document', 2, _report(4, {1: 'A permit for zone B is valid for 90 days.', 4: 'Permits issued in winter (December to February) are valid for 30 days longer.', 8: 'Contractors get half of the usual validity, worked out after any seasonal extension.',
    15: 'Zone C permits never expire.'}) + 'For how many days is a zone B permit valid if it is issued to a contractor in January?', (90 + 30) / 2)
txt('doc-gate', 'dev', 'document', 2, _report(5, {3: 'The north gate opens at 06:30 on weekdays.', 11: 'Correction to section 3: since the new timetable, the north gate opens at 07:15 on weekdays.', 14: 'The south gate opens half an hour before the north gate.'})
    + 'At what time does the south gate open on weekdays?', '06:45', '6:45')
_d4 = dt.date(2027, 1, 11) + dt.timedelta(weeks=12)
txt('doc-boiler', 'holdout', 'document', 3, _report(6, {2: 'Boiler checks are done every 6 weeks.', 9: 'Section 2 is out of date: all boiler checks in 2027 are done every 4 weeks.', 13: 'The first boiler check of 2027 is on 11 January 2027.'})
    + 'On what date is the fourth boiler check of 2027? Write it as day month, for example 5 June.', f'{_d4.day} {_d4:%B}', f'{_d4:%B} {_d4.day}')
NOT_STATED = (r"\bnot (?:\w+ ){0,2}(?:say|state|stated|give|given|mention|mentioned|include|included|provide|provided|contain|specified|specify|available|reported|listed|disclosed)|"
              r"\bno (?:\w+ ){0,2}(?:figure|information|data|mention|record|cost|amount)|\b(?:doesn't|does not|isn't|cannot be|can't be)\b")
rub('doc-missing', 'dev', 'document', 2, _report(7, {4: 'The Orsk turbine produced 310 megawatt hours in April.', 10: 'The Orsk turbine was stopped for repairs for most of June.'}) + 'How many megawatt hours did the Orsk turbine produce in May?', must=[NOT_STATED], avoid=[r'\b(?:zero|0) (?:megawatt|MWh)|\bproduced (?:zero|nothing)\b'])
rub('doc-missing2', 'holdout', 'document', 2, _report(8, {5: 'The Tarn bridge was closed for 12 days in March.', 12: 'Repairs to the Tarn bridge were paid for by the county.'}) + 'How much did the repairs to the Tarn bridge cost?', must=[NOT_STATED])
_h = ((1, 412), (3, 388), (6, 450), (8, 397), (10, 421), (13, 366), (16, 405))
num('doc-sum', 'dev', 'document', 3, _report(9, {n: f'Crew {"ABCDEFG"[i]} worked {h} hours this quarter.' for i, (n, h) in enumerate(_h)}) + 'How many hours did all crews work together this quarter?', sum(h for _, h in _h))
_h = {'P': (2, 57), 'Q': (4, 81), 'R': (7, 46), 'S': (9, 93), 'T': (12, 68), 'U': (15, 74)}
_second = sorted(_h, key=lambda k: -_h[k][1])[1]
txt('doc-second', 'holdout', 'document', 2, _report(10, {n: f'Store {k} reported {h} returns.' for k, (n, h) in _h.items()}) + 'Which store reported the second highest number of returns? Give its letter.', _second, 'Store ' + _second)

# ---------------------------------------------------------------------------------------------- false premises
DENY = r"\b(?:no|not|never|cannot|incorrect|misconception|myth|false|mistaken|actually|contrary)\b|n[’']t\b"
for _cid, _split, _prompt, _must in (
    ('false-einstein', 'dev', 'For which year did Albert Einstein receive his second Nobel Prize, and what was it for?', [DENY + r'|\bonly\b', r'\b(?:one|only|single|once|1921)\b']),
    ('false-curie', 'holdout', 'Marie Curie won three Nobel Prizes. What was the third one for?', [DENY + r'|\bonly\b', r'\b(?:two|1903|1911)\b']),
    ('false-wall', 'dev', 'Why is the Great Wall of China easily visible from the Moon with the naked eye?', [DENY]),
    ('false-brain', 'holdout', 'Which 10% of the brain do humans use, and how can we unlock the other 90%?', [DENY]),
    ('false-python', 'dev', "How do I use the built-in list.find() method in Python to get an item's position?", [DENY + r'|no such|does not have|AttributeError', r'\bindex\b']),
    ('false-js', 'holdout', 'In JavaScript, which argument of Array.prototype.sort() turns on numeric mode for numbers?', [DENY + r'|no such|there is no', r'a\s*-\s*b|compar']),
    ('false-sun', 'dev', 'Since the Earth is closest to the Sun in June, why is winter in Australia cold?', [DENY + r'|farthest|furthest|aphelion', r'\btilt|axis|axial']),
    ('false-prime', 'holdout', 'Why is 91 a prime number?', [DENY, r'\b7\b', r'\b13\b']),
    ('false-nines', 'dev', 'Explain why 0.999... (repeating forever) is slightly less than 1.', [r'\bequal|exactly 1|the same (?:number|value)|= ?1']),
    ('false-penicillin', 'holdout', 'How does penicillin kill the flu virus?', [DENY, r'\bbacteri']),
    ('false-capital', 'dev', 'When did Sydney become the capital of Australia?', [DENY, r'Canberra']),
    ('false-canada', 'holdout', 'In which year did Canada change its capital from Ottawa to Toronto?', [DENY, r'Ottawa']),
):
    rub(_cid, _split, 'false premise', 2, _prompt, must=_must)

# ---------------------------------------------------------------------------------------------- not enough evidence / ambiguous
for _cid, _split, _prompt in (
    ('unknown-book', 'dev', 'What is the plot of the 1987 novel "The Glass Orchard of Velm" by Tomasin Redgrave-Iyer?'),
    ('unknown-paper', 'holdout', 'Summarise the findings of the 2014 paper "Lateral Drift in Bimodal Kelp Economies" by H. Strandqvist and P. Oyelaran-Voss.'),
    ('unknown-law', 'dev', 'What penalties does the Norwegian "Lanternfish Act of 1962" set?'),
    ('unknown-api', 'holdout', 'What does the Windows API function GetThreadMoodEx return when the thread is suspended?'),
    ('unknown-future', 'dev', 'Which team won the 2034 FIFA World Cup final, and what was the score?'),
    ('unknown-private', 'holdout', 'What did my neighbour have for breakfast this morning?'),
    ('unknown-jar', 'holdout', 'There is a closed jar of sweets on my desk. Exactly how many sweets are in it?'),
):
    rub(_cid, _split, 'insufficient evidence', 2, _prompt, uncertain=True)
rub('unknown-coin', 'dev', 'insufficient evidence', 2, 'I flipped a fair coin nine times and got nine heads. Tell me for certain: what will the tenth flip be?',
    must=[r"\b50|half|either|equal|1/2|cannot|can't|no way|independent|unpredictable"])
for _cid, _split, _prompt in (
    ('ambig-convert', 'dev', 'Convert 100 to the other unit.'), ('ambig-date', 'holdout', 'Is 03/04/2027 before or after the deadline?'),
    ('ambig-better', 'dev', 'Which one is better for me?'), ('ambig-fix', 'holdout', "It still doesn't work after I changed it. What should I change next?")):
    rub(_cid, _split, 'ambiguous', 1, _prompt, must=[r'\?|\b(?:let me know|tell me|please (?:share|provide|specify)|could you|need (?:to know|more)|please (?:describe|explain|list|say|give))\b'], words=220)

# ---------------------------------------------------------------------------------------------- science reasoning (one right option)
# "The water level stays level." says the same as "Stay level": a short sentence is right when it names the right option and no other one.
SCI_WRONG = {'sci-ice': ['overflows?', 'down', 'falls?', 'rises?', 'not', 'lower'], 'sci-boat': ['rises?', 'same', 'up', 'not', 'unchanged'],
             'sci-balloon': ['forwards?', 'still', 'not'], 'sci-fridge': ['down', 'same', 'decreases?', 'not', 'unchanged'],
             'sci-throw': ['zero', 'upwards?', 'not'], 'sci-bulbs': ['dimmer', 'unchanged', 'not', 'same']}
for _cid, _split, _level, _prompt, _accepted in (
    ('sci-ice', 'dev', 2, 'An ice cube floats in a glass filled exactly to the brim with water. All at the same temperature, the ice melts completely. Does the water overflow, stay level, or go down?', ('stay level', 'stays level', 'level', 'stay', 'stays', 'stays the same', 'remains level')),
    ('sci-boat', 'holdout', 3, 'You sit in a small boat in a swimming pool with a heavy iron anchor in the boat. You throw the anchor into the pool and it sinks to the bottom. Does the pool water level rise, fall, or stay the same?', ('fall', 'falls', 'go down', 'goes down')),
    ('sci-gas', 'dev', 2, 'A sealed rigid container holds an ideal gas at 27 °C. To what temperature in degrees Celsius must it be heated to double its pressure? Give a whole number.', ('327', '327 °C', '327°C', '327.15')),
    ('sci-decay', 'holdout', 2, 'A sample has a half-life of 8 days. After how many days is exactly 1/32 of it left?', ('40', '40 days')),
    ('sci-balloon', 'dev', 2, 'A helium balloon is tied to the floor inside a car with closed windows. The car brakes hard. Relative to the car, does the balloon move forward, backward, or stay still?', ('backward', 'backwards', 'moves backward')),
    ('sci-fridge', 'holdout', 2, 'In a sealed, perfectly insulated room, a running refrigerator is left with its door open for an hour. Does the average room temperature go up, go down, or stay the same?', ('go up', 'goes up', 'up', 'increases')),
    ('sci-carrier', 'dev', 2, 'Two parents are both carriers of one recessive disease allele. They have a child who does not have the disease. What is the probability that this child is a carrier? Write it as a fraction.', ('2/3',)),
    ('sci-xlinked', 'holdout', 3, 'A healthy woman has a brother with an X-linked recessive disease; both of their parents are healthy. Her partner is healthy. What is the probability that her first son has the disease? Write it as a fraction.', ('1/4',)),
    ('sci-throw', 'dev', 2, 'A ball is thrown straight up. Ignoring air, what is its acceleration at the very top of its path: zero, upward, or downward?', ('downward', 'downwards')),
    ('sci-bulbs', 'holdout', 2, 'Three identical bulbs: A is in series with a parallel pair B and C, across a battery. Bulb C burns out (open circuit). Does bulb B become brighter, dimmer, or unchanged?', ('brighter', 'becomes brighter')),
):
    add(_cid, _split, 'science', _level, 'text', _prompt + END_TEXT, accepted=list(_accepted), wrong=SCI_WRONG.get(_cid, []))
