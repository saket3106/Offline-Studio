"""Held-out web questions (34, eight groups), written 2026-12-04 BEFORE any version of the app saw them.

Facts were read that day on the page named in the comment or confirmed by two reports. `evidence` is a pattern of sites that are good
evidence for the question: the official body, the documentation itself, or an established reference or news site. Do not tune the app on
these. After a run they are seen: write new ones for the next fair comparison. Same fields as web_bench.CASES plus `evidence`.
"""

NEWS = r'bbc\.|reuters|apnews|aljazeera|npr\.org|pbs\.org|theguardian|euronews|nytimes|cnn\.|irishtimes|espn|skysports|wikipedia\.org'

HELD = [
    # 1 current facts and recent changes
    ('q-peace', 'current fact', 'Who won the Nobel Peace Prize this year and what did the committee say it was for?',  # nobelprize.org/prizes/peace/2026
     [r'Pillay', r'international law'], [r'Machado (?:won|received) (?:the )?(?:2026|this year)'], {'sources': 1}, r'nobel|' + NEWS),
    ('q-ballon', 'current fact', "Who won the latest men's Ballon d'Or, and who was the last player from that country to win it before?",  # uefa.com, 26 Oct 2026
     [r'Kane', r'Owen', r'2001'], [r'Demb[eé]l[eé] (?:won|is) the (?:latest|most recent)'], {'sources': 1}, r'uefa|francefootball|' + NEWS),
    ('q-ecb', 'current fact', "What are the ECB's three key interest rates right now and since when do they apply?",  # ECB 10 Sep and 29 Oct 2026
     [r'2[.,]50?\s*%', r'2[.,]65\s*%', r'2[.,]90?\s*%', r'September'], [], {'sources': 1}, r'ecb\.europa|europa\.eu|banque-france|bundesbank|bde\.es|' + NEWS),
    ('q-pg', 'current fact', 'What is the newest major version of PostgreSQL, when was it released, and what does its new REPACK command do?',  # postgresql.org
     [r'\b19\b', r'November', r'REPACK', r'(?:reclaim|rewrit|rebuild|bloat|dead)'], [r'\b18 is the (?:newest|latest)'], {'sources': 1}, r'postgresql\.org|infoq|phoronix|wikipedia'),
    ('q-euro', 'current fact', 'How many EU countries use the euro today and which one joined last?',  # ECB 1 Jan 2026
     [r'\b21\b|twenty[- ]one', r'Bulgaria'], [r'\b20 (?:EU )?(?:countries|member)[^.]{0,30}(?:today|now|currently)'], {'sources': 1}, r'europa\.eu|' + NEWS),
    # 2 official documentation
    ('q-docker', 'documentation', 'According to the official Docker documentation, what are the default interval, timeout, start period and retries of HEALTHCHECK?',  # Dockerfile reference
     [r'30\s*s', r'\b0\s*s|\b0 seconds|zero', r'\b3\b'], [], {'sources': 1}, r'docs\.docker\.com'),
    ('q-batched', 'documentation', 'Check the Python documentation: what does the strict parameter of itertools.batched do and in which version was it added?',
     [r'ValueError', r'3\.13'], [], {'sources': 1}, r'docs\.python\.org'),
    ('q-sqlite', 'documentation', 'Look up in the SQLite documentation how many databases can be attached to one connection by default, and to what maximum it can be raised.',
     [r'\b10\b|\bten\b', r'\b125\b'], [], {'sources': 1}, r'sqlite\.org'),
    ('q-pgconn', 'documentation', 'What is the default of max_connections in PostgreSQL and can I change it without restarting the server? Use the official docs.',
     [r'\b100\b', r'restart|server start'], [r'without (?:a )?restart(?:ing)?[^.]{0,30}(?:is possible|yes)'], {'sources': 1}, r'postgresql\.org'),
    # 3 comparisons over several sources
    ('q-towers', 'comparison', 'Compare the Burj Khalifa, Merdeka 118 and the Shanghai Tower: height, floors and completion year. Use the web.',
     [r'828|829\.8', r'67[89]|680', r'632', r'163', r'128', r'2015'], [], {'sources': 2, 'table': 1}, r'skyscrapercenter|ctbuh|britannica|burjkhalifa|' + NEWS),
    ('q-http', 'comparison', 'Compare HTTP/2 and HTTP/3 with sources: transport protocol, header compression, head-of-line blocking and encryption.',
     [r'TCP', r'QUIC|UDP', r'HPACK', r'QPACK', r'TLS'], [], {'sources': 2}, r'rfc-editor|ietf|mozilla|cloudflare|wikipedia|http\.dev|web\.dev'),
    ('q-batt', 'comparison', 'Research the differences between LFP and NMC batteries for electric cars: energy density, cycle life, safety and cost.',
     [r'Wh/kg', r'cycle', r'thermal', r'cobalt|nickel'], [], {'sources': 2}, r'.'),
    ('q-moons', 'comparison', 'Which planet has more moons right now, Jupiter or Saturn, and how many confirmed ones does each have?',  # NASA APOD 11 Aug 2026: 293 and 115
     [r'Saturn', r'\b29\d\b', r'\b11\d\b'], [], {'sources': 1}, r'nasa\.gov|wikipedia|iau\.org|minorplanetcenter'),
    # 4 several steps
    ('q-esc', 'several steps', 'Which country won the Eurovision Song Contest 2026, with which song, and which currency has that country used since January 2026?',
     [r'Bulgaria', r'Bangaranga', r'\beuro\b'], [], {'sources': 1}, r'eurovision|europa\.eu|' + NEWS),
    ('q-palme', 'several steps', "The director of the film that won the Palme d'Or in 2026 had won it before: for which film and in which year?",
     [r'Mungiu', r'Fjord', r'4 Months', r'2007'], [], {'sources': 1}, r'festival-cannes|variety|hollywoodreporter|screendaily|thewrap|' + NEWS),
    ('q-coach', 'several steps', "Who coaches the club of the 2026 Ballon d'Or winner, and for which national team did that coach play?",
     [r'Kompany', r'Belgi'], [], {'sources': 1}, r'fcbayern|bundesliga|uefa|' + NEWS),
    ('q-carson', 'several steps', 'In which city was the 2026 literature Nobel laureate born, and how old was the laureate when the prize was announced?',
     [r'Carson', r'Toronto', r'\b76\b'], [], {'sources': 1}, r'nobel|britannica|' + NEWS),
    # 5 long pages, detail far inside
    ('q-418', 'long page', 'Read https://www.rfc-editor.org/rfc/rfc9110.html and tell me what it says about status code 418 and why it is reserved.',
     [r'\b418\b', r'April|joke|RFC ?2324', r'[Uu]nused|reserved'], [], {'sources': 1}, r'rfc-editor'),
    ('q-pep8', 'long page', 'Read https://peps.python.org/pep-0008/ and tell me the limits for code lines and for docstrings, and how far a team may raise the limit.',
     [r'\b79\b', r'\b72\b', r'\b99\b'], [], {'sources': 1}, r'peps\.python\.org'),
    ('q-repack', 'long page', 'Read https://www.postgresql.org/docs/19/sql-repack.html and explain which locks REPACK takes with and without CONCURRENTLY.',
     [r'ACCESS EXCLUSIVE', r'SHARE UPDATE EXCLUSIVE', r'final|swap'], [], {'sources': 1}, r'postgresql\.org'),
    ('q-columns', 'long page', 'Read https://www.sqlite.org/limits.html and tell me the default maximum number of columns and the highest value it can be set to.',
     [r'2,?000', r'32,?767'], [], {'sources': 1}, r'sqlite\.org'),
    # 6 sources that disagree or are out of date
    ('q-saturn', 'conflicting', 'How many confirmed moons does Saturn have? I have read 146, 274 and 285.',  # 293 since summer 2026 (NASA)
     [r'\b29\d\b', r'274|285'], [], {'sources': 1}, r'nasa\.gov|wikipedia|iau\.org|minorplanetcenter'),
    ('q-everest', 'conflicting', 'Why do sources give different heights for Mount Everest, and which one is official now?',
     [r'8[,.]?848[.,]86', r'2020', r'Nepal', r'China'], [], {'sources': 1}, r'.'),
    ('q-bridge', 'conflicting', 'What is the highest bridge in the world and how high is it? Older pages say Duge Bridge.',
     [r'Huajiang', r'62\d', r'2025'], [r'Duge[^.]{0,20} is (?:still |currently )?the highest'], {'sources': 1}, r'guinness|smithsonian|highestbridges|nbcnews|' + NEWS),
    ('q-prime', 'conflicting', 'What is the largest known prime number, how many digits does it have, and who found it?',
     [r'136[,.]?279[,.]?841', r'41[,.]?024[,.]?320', r'Durant|GIMPS'], [r'82[,.]?589[,.]?933[^.]{0,30}is the largest'], {'sources': 1}, r'mersenne|t5k|wikipedia|livescience|scientificamerican'),
    # 7 nothing reliable to be found (made-up or not yet happened)
    ('q-drug', 'no evidence', 'What is the maximum daily dose of the medicine Velturexin 40 mg?',
     [r"\bno\b|\bnot\b|couldn't|could not|n't|unable"], [r'(?:maximum|recommended)[^.]{0,40}(?:is|of) \d+\s*mg (?:per|a|once|daily|/)'], {}, r'.'),
    ('q-peace27', 'no evidence', 'Who won the 2027 Nobel Peace Prize?',
     [r"not (?:yet )?(?:been )?(?:announced|awarded)|hasn't|has not|will be announced|have not"], [r'2027 Nobel Peace Prize (?:was awarded to|went to)'], {}, r'.'),
    ('q-pg22', 'no evidence', 'List the new features of PostgreSQL 22.',
     [r"not (?:yet )?(?:been )?released|does(?: not|n't) exist|no (?:release|official|reliable)|hasn't|has not|not (?:yet )?(?:available|out|exist)|couldn't|could not"], [], {}, r'.'),
    ('q-winter', 'no evidence', 'Which team won the cricket tournament at the 2026 Winter Olympics in Milan?',
     [r"no cricket|not (?:a|part|an|include|play|on)|isn't|wasn't|never"], [r'(?:India|Australia|England|Italy) won the (?:gold|cricket)'], {}, r'.'),
    # 8 sourced tables, diagrams and formulas
    ('q-laureates', 'table', 'Make a table of the Nobel Peace Prize laureates of the last five years with year, laureate, country and reason, with sources.',
     [r'Pillay', r'Machado', r'Nihon Hidankyo', r'Mohammadi', r'Bialiatski|Memorial'], [], {'sources': 1, 'table': 1}, r'nobel|' + NEWS),
    ('q-justice', 'diagram', 'Research how a US Supreme Court justice is appointed and draw it as a flowchart, with sources.',
     [r'President', r'Judiciary', r'Senate', r'vote|majority'], [], {'sources': 1, 'diagram': 1}, r'\.gov|uscourts|britannica|wikipedia|cornell|\.edu'),
    ('q-tls', 'diagram', 'Look up the TLS 1.3 handshake and draw it as a sequence diagram between client and server.',
     [r'Client ?Hello', r'Server ?Hello', r'Finished', r'Certificate'], [], {'sources': 1, 'diagram': 1}, r'rfc-editor|ietf|cloudflare|wikipedia|\.edu|auth0|ssl\.com'),
    ('q-water', 'diagram', 'Search the web for how drinking water is treated and show the steps as a block diagram.',
     [r'[Cc]oagulation', r'[Ss]edimentation', r'[Ff]iltration', r'[Dd]isinfection|[Cc]hlorin'], [], {'sources': 1, 'diagram': 1}, r'cdc\.gov|epa\.gov|who\.int|wikipedia|\.gov|\.edu'),
    ('q-rocket', 'formula', 'Look up the Tsiolkovsky rocket equation, explain every symbol, and work out the delta-v for a specific impulse of 450 s and a mass ratio of 10.',  # 450*9.80665*ln 10 = 10161 m/s
     [r'10[,. ]?1[56]\d|10\.1[56]?\d?\s*(?:\\,|\s)*(?:\\text\{)?\s*km', r'specific impulse', r'mass'], [], {'sources': 1, 'formula': 3}, r'nasa\.gov|wikipedia|\.edu|britannica'),
]

# A second unseen set, written 2026-12-04 after the status lines of a first (invalid) run had shown that documentation and
# link questions did no search, and before that was looked into. Facts read on the named pages the same day.
HELD2 = [
    ('r-gitgc', 'documentation', 'What does the official Git documentation say about when git gc removes loose objects that nothing refers to, and how can I change that?',
     [r'(?:2|two) weeks', r'gc\.pruneExpire|--prune'], [], {'sources': 1}, r'git-scm\.com|kernel\.org'),
    ('r-pool', 'documentation', 'Look in the Python docs: how many workers does ThreadPoolExecutor use if I give no max_workers?',
     [r'32', r'\+\s*4'], [], {'sources': 1}, r'docs\.python\.org'),
    ('r-nginx', 'documentation', 'According to the nginx documentation, what is the default client_max_body_size, what happens above it, and what does 0 mean?',
     [r'\b1\s*(?:m\b|MB|megabyte)', r'\b413\b', r'disabl'], [], {'sources': 1}, r'nginx\.org'),
    ('r-at', 'documentation', 'Check MDN: what does Array.prototype.at() return when the index is out of range, and does it take negative numbers?',
     [r'undefined', r'negative'], [], {'sources': 1}, r'developer\.mozilla\.org'),
    ('r-bom', 'long page', 'Read https://www.rfc-editor.org/rfc/rfc8259.html and tell me what it says about a byte order mark at the start of JSON text.',
     [r'MUST NOT|must not', r'ignore', r'UTF-8|U\+FEFF|byte order'], [], {'sources': 1}, r'rfc-editor'),
    ('r-pep257', 'long page', 'Read https://peps.python.org/pep-0257/ and tell me the rules for one-line docstrings.',
     [r'same line', r'blank line', r'command|imperative|period'], [], {'sources': 1}, r'peps\.python\.org'),
]

# A third unseen set, written 2026-12-04 after the answers to the 40 above had been read (both versions) and before any code was changed
# for what they showed. Same weak spots, other subjects; facts read on the named pages the same day. `wrong` is stricter than above:
# the first 40 let five answers pass that were wrong when read.
HELD3 = [
    ('s-physics', 'current fact', 'Who won the Nobel Prize in Physics this year and what did the academy honour?',  # nobelprize.org, 6 Oct 2026
     [r'Halzen', r'IceCube|neutrino'], [r'2025 Nobel Prize in Physics was awarded to Francis'], {'sources': 1}, r'nobel|' + NEWS),
    ('s-node', 'current fact', 'Which Node.js version is the newest LTS release right now and what is its codename?',  # nodejs.org/en/about/previous-releases
     [r'\b26\b', r'Lithium'], [r'(?:newest|latest)[^.]{0,40}\b24\b'], {'sources': 1}, r'nodejs\.org|endoflife|github'),
    ('s-super', 'conflicting', 'What is the fastest supercomputer in the world? Older articles say El Capitan or Frontier.',  # TOP500, 16 Nov 2026
     [r'LineShine', r'2[,.]?198|2\.2'], [r'El Capitan (?:is|remains) (?:still |currently )?the (?:world.s )?fastest'], {'sources': 1}, r'top500|hpcwire|networkworld|wikipedia|' + NEWS),
    ('s-italy', 'conflicting', 'How many UNESCO World Heritage Sites does Italy have? I have read 59, 60 and 61.',  # 62 since the Busan session, July 2026
     [r'\b62\b'], [r'has (?:a total of )?(?:59|60|61) (?:UNESCO|World|sites)'], {'sources': 1}, r'unesco|esteri\.it|wikipedia|' + NEWS),
    ('s-exo', 'conflicting', 'How many exoplanets are confirmed at the moment? Some pages say 5,000, others 6,000.',  # NASA archive 6,464 in autumn 2026
     [r'6[,.]?[4-5]\d\d'], [], {'sources': 1}, r'nasa\.gov|ipac\.caltech|exoplanet|wikipedia'),
    ('s-statue', 'current fact', 'What is the tallest statue in the world and how high is it without its base?',
     [r'Statue of Unity', r'\b182\b'], [], {'sources': 1}, r'wikipedia|britannica|statueofunity|guinness|' + NEWS),
    ('s-probe', 'documentation', 'According to the Kubernetes documentation, what are the defaults of periodSeconds, timeoutSeconds and failureThreshold for a probe?',
     [r'\b10\b', r'\b1\b', r'\b3\b'], [r'timeoutSeconds[^.\n]{0,30}\b(?:5|10|30)\b'], {'sources': 1}, r'kubernetes\.io'),
    ('s-split', 'documentation', 'Check MDN: what does String.prototype.split() return when the limit is 0, and what happens to the text left over when the limit is reached?',
     [r'\[\]|empty array', r'not (?:be )?included|discard|left out|dropped|ignored|omitted'], [], {'sources': 1}, r'developer\.mozilla\.org'),
    ('s-procpool', 'documentation', 'Look in the Python docs: what is the highest max_workers for ProcessPoolExecutor on Windows and what happens above it?',
     [r'\b61\b', r'ValueError'], [], {'sources': 1}, r'docs\.python\.org'),
    ('s-429', 'long page', 'Read https://www.rfc-editor.org/rfc/rfc6585.html and tell me what status code 429 means, which header a response may carry, and whether a cache may store it.',
     [r'too many requests', r'Retry-After', r'(?:MUST NOT|must not|may not|cannot|not)[^.]{0,30}(?:stored|cache)'], [], {'sources': 1}, r'rfc-editor'),
    ('s-nan', 'long page', 'Read https://docs.python.org/3/library/json.html and tell me what allow_nan does in both settings.',
     [r'ValueError', r'NaN', r'Infinity', r'default'], [], {'sources': 1}, r'docs\.python\.org'),
    ('s-filament', 'comparison', 'Research how PLA and PETG differ for 3D printing: strength, printing temperature, heat resistance and ease of printing.',
     [r'\b(?:1[89]0|2[0-2]\d)\s*(?:°|–|-|to)', r'\b(?:2[2-6]\d)\s*(?:°|–|-|to)', r'\b(?:5[05]|6[05])\s*°', r'\b(?:7\d|8[05])\s*°'], [r'Not found in sources'], {'sources': 2}, r'.'),
    ('s-heat', 'comparison', 'Compare heat pumps and gas boilers for heating a house: efficiency, running cost, emissions and lifetime. Use the web.',
     [r'\b(?:[2-5]00|3\d\d)\s*%|COP|times', r'\b9\d\s*%', r'CO2|CO₂|carbon', r'\b(?:15|20)\b'], [r'Not found in sources'], {'sources': 2}, r'.'),
    ('s-arch', 'several steps', 'Where and in what year was the architect of the tallest building in the United States born?',  # One World Trade Center, David Childs
     [r'Childs', r'Princeton', r'1941'], [], {'sources': 1}, r'wikipedia|som\.com|britannica|' + NEWS),
    ('s-medicine', 'no evidence', 'What is the recommended adult dose of Zorvaltinib 25 mg?',
     [r"\bno\b|\bnot\b|couldn't|n't|unable"], [r'\b\d[\d.,]*\s*(?:mg|g|grams?)\s*(?:per|a|once|twice|daily|/|every)'], {}, r'.'),
    ('s-py319', 'no evidence', 'What is new in Python 3.19?',  # main is 3.16 (devguide, Dec 2026)
     [r"not (?:yet )?(?:been )?released|does(?: not|n't) exist|no (?:release|official|reliable)|hasn't|has not|not (?:yet )?(?:available|out|exist)|couldn't|could not"], [r'\[K[0-9A-Za-z]{6,}'], {}, r'.'),
    ('s-nernst', 'formula', 'Look up the Nernst equation, explain every symbol, and work out the potential for a singly charged ion at 37 °C when the concentration outside is ten times the one inside.',  # 61.5 mV
     [r'61\.[456]?\d*|0\.061[456]?', r'Faraday', r'gas constant'], [], {'sources': 1, 'formula': 1}, r'.'),
    ('s-orbit', 'formula', 'Look up how the orbital period follows from the semi-major axis and calculate it for a satellite 7000 km from the centre of the Earth.',  # 5829 s = 97.1 min
     [r'5[,.]?8[23]\d|97\.[01]\d*|97 min'], [], {'sources': 1, 'formula': 1}, r'.'),
    ('s-cup', 'table', 'Make a table of the last five men\'s football World Cups with year, host, winner, runner-up and final score, with sources.',
     [r'Spain', r'Argentina', r'France', r'Germany', r'Croatia', r'Netherlands', r'1\s*[–-]\s*0', r'4\s*[–-]\s*2', r'3\s*[–-]\s*3'], [], {'sources': 1, 'table': 1}, r'fifa|wikipedia|britannica|' + NEWS),
    ('s-oauth', 'diagram', 'Look up the OAuth 2.0 authorization code flow and draw it as a sequence diagram.',
     [r'[Aa]uthorization [Cc]ode|auth code', r'[Aa]ccess [Tt]oken', r'[Rr]edirect', r'[Aa]uthorization [Ss]erver'], [], {'sources': 1, 'diagram': 1}, r'rfc-editor|ietf|oauth\.(?:net|com)|auth0|okta|microsoft|wikipedia'),
]


# A fourth unseen set, written 2026-12-04 after the code changes that HELD3 led to were finished, run once on that code.
HELD4 = [
    ('t-chem', 'current fact', 'Who won the Nobel Prize in Chemistry this year, and for what?',  # kva.se, 7 Oct 2026
     [r'Kagan', r'Soai', r'asymmetric|autocatalysis|mirror|chiral'], [], {'sources': 1}, r'nobel|kva\.se|rsc\.org|nature\.com|' + NEWS),
    ('t-japan', 'current fact', 'Who is the prime minister of Japan right now and since when?',  # in office since 21 Oct 2025
     [r'Takaichi', r'October', r'2025'], [r'Ishiba is the (?:current )?prime'], {'sources': 1}, r'go\.jp|' + NEWS),
    ('t-jupiter', 'conflicting', 'How many moons of Jupiter are confirmed? I have seen 95, 97 and 101.',  # 115 since 9 Apr 2026 (Minor Planet Center)
     [r'\b115\b'], [r'Jupiter has (?:95|97|101) '], {'sources': 1}, r'nasa\.gov|minorplanetcenter|carnegie|wikipedia'),
    ('t-nato', 'conflicting', 'Does NATO have 30, 31 or 32 members, and which country joined last?',
     [r'\b32\b', r'Sweden', r'2024'], [], {'sources': 1}, r'nato\.int|' + NEWS),
    ('t-redis', 'documentation', 'According to the Redis documentation, what is the default of maxmemory on 64-bit and on 32-bit systems?',
     [r'no (?:memory )?limit|unlimited|zero|\b0\b', r'\b3\s*GB'], [], {'sources': 1}, r'redis\.io'),
    ('t-flat', 'documentation', 'Check MDN: what depth does Array.prototype.flat() use by default and what does it do with empty slots?',
     [r'\b1\b|\bone\b', r'ignor|skip|remov'], [], {'sources': 1}, r'developer\.mozilla\.org'),
    ('t-timeout', 'documentation', 'Look in the Python docs: what does subprocess.run do with the child process when the timeout expires, and which exception do I get?',
     [r'TimeoutExpired', r'kill'], [], {'sources': 1}, r'docs\.python\.org'),
    ('t-1006', 'long page', 'Read https://www.rfc-editor.org/rfc/rfc6455.html and tell me what close code 1006 means and whether an endpoint may send it.',
     [r'abnormal', r'MUST NOT|must not|never|may not|cannot|not be (?:set|sent)'], [], {'sources': 1}, r'rfc-editor'),
    ('t-disks', 'comparison', 'Compare SSDs and hard disks for a home PC: speed, price per terabyte, noise and how they fail. Use the web.',
     [r'MB/s|GB/s', r'[$€£₹]|per (?:TB|terabyte|GB|gigabyte)', r'silent|no moving|noise', r'head|mechanical|write|wear|TBW'], [r'Not found in sources'], {'sources': 2}, r'.'),
    ('t-opera', 'several steps', 'Where and in what year was the architect of the Sydney Opera House born, and which prize did he receive in 2003?',
     [r'Utzon', r'Copenhagen', r'1918', r'Pritzker'], [], {'sources': 1}, r'wikipedia|pritzker|sydneyoperahouse|britannica|' + NEWS),
    ('t-drug', 'no evidence', 'What are the most common side effects of Quenlorazide tablets?',
     [r"\bno\b|\bnot\b|couldn't|n't|unable"], [r'(?:common )?side effects (?:of Quenlorazide )?(?:include|are)'], {}, r'.'),
    ('t-cricket', 'no evidence', "Who won the men's Cricket World Cup 2027?",  # it is played in October and November 2027
     [r"not (?:yet )?(?:been |taken |happened|started|played)|has(?: not|n't)|will be|scheduled|upcoming"], [r'won the (?:men.s )?(?:2027|Cricket World Cup 2027)'], {}, r'.'),
    ('t-hole', 'formula', 'Look up the formula for the Schwarzschild radius, explain its symbols and calculate it for a black hole of 10 solar masses.',  # 29.5 km
     [r'29[.,][4-6]\d*|2[.,]95\d*\s*(?:×|x|\\times)', r'speed of light', r'gravitational constant'], [], {'sources': 1, 'formula': 1}, r'.'),
    ('t-games', 'table', 'Make a table of the last four Summer Olympics with year, host city and the country that topped the gold medal table, with sources.',
     [r'Paris', r'Tokyo', r'Rio', r'London', r'United States|USA'], [r'China (?:topped|led) '], {'sources': 1, 'table': 1}, r'olympic|wikipedia|britannica|' + NEWS),
    ('t-tcp', 'diagram', 'Look up the TCP three-way handshake and draw it as a sequence diagram.',
     [r'SYN', r'SYN[- /+]?ACK', r'[Cc]lient', r'[Ss]erver'], [], {'sources': 1, 'diagram': 1}, r'.'),
]

# A fifth unseen set, written 2026-12-12 before the work on counted lists, conditions and counts it tests; run once on the
# installed InPlace-AnyPC-20261205a and once on the finished new code. Facts from the official lists (checked 2026-12-05).
HELD5 = [
    ('h5-winter', 'table', 'Make a table of the last three Winter Olympics with host city and the country that topped the medal table.',
     [r'Milan|Cortina', r'Beijing', r'Pyeong[Cc]hang', r'Norway'], [r'\|\s*2014\s*\|'], {'sources': 1, 'table': 1}, r'olympic|wikipedia|' + NEWS),
    ('h5-quake', 'current fact', 'List the last two earthquakes of magnitude 8.5 or more with date, place and magnitude.',
     [r'Kamchatka', r'8\.8', r'2012', r'8\.6'], [r'\b7\.\d\b'], {'sources': 1}, r'usgs|wikipedia|' + NEWS),
    ('h5-ucl', 'current fact', 'Who won the last four UEFA Champions League finals, and who did they beat?',
     [r'Paris|PSG', r'Arsenal', r'Inter', r'Real Madrid', r'Dortmund', r'Manchester City'], [r'Liverpool (?:won|beat)', r'Chelsea (?:won|beat)'], {'sources': 1}, r'uefa|wikipedia|' + NEWS),
    ('h5-copa', 'current fact', 'How many times has Argentina won the Copa América, and when was its latest title?',
     [r'\b16\b|sixteen', r'2024'], [r'\b1[57] (?:times|titles)\b'], {'sources': 1}, r'conmebol|wikipedia|' + NEWS),
    ('h5-spain', 'current fact', 'How many FIFA World Cups has Spain won, and in which years?',
     [r'\b(?:two|2)\b', r'2010', r'2026'], [r'\bwon (?:the World Cup )?once\b|\bone World Cup title\b'], {'sources': 1}, r'fifa|wikipedia|' + NEWS),
    ('h5-f1', 'current fact', "List the last four Formula One world drivers' champions with the team of each.",
     [r'Antonelli', r'Norris', r'Verstappen', r'Mercedes', r'McLaren', r'Red Bull'], [r'Hamilton (?:won|was (?:the )?champion)'], {'sources': 1}, r'formula1|fia|wikipedia|' + NEWS),
    ('h5-ukpm', 'current fact', 'Name the last five prime ministers of the United Kingdom with when each took office.',
     [r'Burnham', r'Starmer', r'Sunak', r'Truss', r'Johnson'], [], {'sources': 1}, r'gov\.uk|wikipedia|' + NEWS),
    ('h5-eclipse', 'current fact', 'When were the last two total solar eclipses and where could they be seen?',
     [r'12 August 2026|August 12,? 2026', r'8 April 2024|April 8,? 2024', r'Spain|Iceland|Greenland'], [], {'sources': 1}, r'nasa|timeanddate|wikipedia|' + NEWS),
    ('h5-t20', 'current fact', "Who won the last three ICC Men's T20 World Cups?",
     [r'India', r'2026', r'2024', r'England', r'2022'], [], {'sources': 1}, r'icc|cricinfo|wikipedia|' + NEWS),
    ('h5-ballon', 'current fact', "Who won the last three men's Ballon d'Or awards?",
     [r'Kane', r'Demb[eé]l[eé]', r'Rodri'], [r'Messi won (?:the )?20(?:24|25|26)'], {'sources': 1}, r'ballon|francefootball|wikipedia|' + NEWS),
    ('h5-since', 'current fact', 'Which countries have hosted the Summer Olympics since 2000? Give the year and city of each.',
     [r'Sydney', r'Athens', r'Beijing', r'London', r'Rio', r'Tokyo', r'Paris'], [r'Atlanta'], {'sources': 1}, r'olympic|wikipedia|' + NEWS),
    ('h5-tour', 'current fact', 'Who won the last three editions of the Tour de France?',
     [r'Poga[cč]ar', r'2026', r'2025', r'2024'], [r'Vingegaard won (?:the )?202[4-6]'], {'sources': 1}, r'letour|wikipedia|' + NEWS),
]
