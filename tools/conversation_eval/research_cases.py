"""The research benchmark: 100 questions in six groups, written 2026-12-19 BEFORE any version of the app saw them.

General knowledge 20, technical 20, scientific 15, current 15, several steps 15, conflicting sources 15. The facts are the
reference answers, set beforehand: established ones from standard references, current ones read that day on the official page
or in two reports (nobelprize.org, federalreserve.gov, uefa.com, wtatennis.com, nasa.gov, sci.gov.in, djangoproject.com,
go.dev, abelprize.no, mathunion reports, ubuntu.com). `evidence` is a pattern of sites that are good evidence. Four questions
have no true answer (kind ends in "no answer"): the right reply says so.

Run the same set on two versions to compare them. Never tune the app on these questions and never change a reference because
an answer missed it; a wrong reference is corrected for both versions and noted here."""

REF = r'wikipedia\.org|britannica|'
NONE = r"not|no |n't|unable|couldn"


def case(ident, kind, question, facts, never=(), evidence=r'.', want=1):
    return (ident, kind, question, list(facts), list(never), {'sources': want} if want else {}, evidence)


GENERAL = [
    ('b-lake', 'Look up the deepest lake in the world and its greatest depth.', [r'Baikal', r'1[,. ]?6[34]\d'], [], REF + 'unesco|usgs|nasa'),
    ('b-univ', 'Which university is the oldest one still operating, and when was it founded? Check the web.', [r'Qarawiyy?in|Karaouine|Bologna', r'859|1088'], [], REF + 'unesco|guinness|unibo'),
    ('b-curie', 'Who was the first person to win two Nobel Prizes, in which fields and in which years?', [r'Curie', r'Physics', r'Chemistry', r'1903', r'1911'], [], REF + 'nobelprize'),
    ('b-cross', 'Look up who founded the International Committee of the Red Cross and which battle gave him the idea.', [r'Dunant', r'Solferino'], [], REF + 'icrc|redcross|nobelprize'),
    ('b-games', 'Search the web: where and when were the first modern Olympic Games held, and about how many nations took part?', [r'Athens', r'1896', r'\b1[2-5]\b'], [], REF + 'olympic'),
    ('b-rail', 'What is the longest single railway line in the world and how long is it?', [r'Trans-?Siberian', r'9[,. ]?2\d\d'], [], REF + 'guinness|rzd'),
    ('b-watch', "Look up who painted The Night Watch, when it was finished and where it hangs today.", [r'Rembrandt', r'1642', r'Rijksmuseum'], [], REF + 'rijksmuseum'),
    ('b-panama', 'When did the Panama Canal open and how long is it? Use the web.', [r'1914', r'\b(?:7[7-9]|8[0-2])(?:\.\d+)?\s*(?:km|kilomet)|\b(?:4[89]|5[01])(?:\.\d+)?[- ]*mi'], [], REF + 'pancanal|history\\.com'),
    ('b-achebe', 'Which novel made Chinua Achebe famous, when was it published, and where does its title come from?', [r'Things Fall Apart', r'1958', r'Yeats|Second Coming'], [], REF + 'nytimes|guardian'),
    ('b-rosetta', 'Look up the Rosetta Stone: in which scripts is it written and where is it kept?', [r'hieroglyph', r'Demotic', r'Greek', r'British Museum'], [], REF + 'britishmuseum'),
    ('b-pole', 'Who reached the South Pole first, on which date, and who arrived about five weeks later?', [r'Amundsen', r'14(?:th)? (?:of )?December|December 14', r'Scott'], [], REF + 'history|rmg|coolantarctica|spri'),
    ('b-eswatini', 'Which African country changed its name in 2018, and what was it called before?', [r'Eswatini', r'Swaziland'], [], REF + 'bbc|reuters|cnn|gov'),
    ('b-konark', 'कोणार्क का सूर्य मंदिर किस राजा ने और किस सदी में बनवाया था? वेब पर देखकर बताओ।', [r'नरसिंह|Narasimha', r'13\s*व|तेरहव|13th|1250|१३'], [], REF + 'unesco|asi|gov'),
    ('b-kaziranga', 'Kaziranga National Park kis state mein hai aur wahan kaun sa janwar sabse famous hai? Web pe check karo.', [r'Assam|असम', r'rhino|gain?da|गैंड'], [], REF + 'unesco|assam|wwf|gov'),
    ('b-zones', 'Which country has the most time zones when overseas territories are counted, and how many does it have?', [r'France', r'\b12\b|\btwelve\b'], [], REF + 'timeanddate|worldatlas'),
    ('b-armada', 'In which year did the Spanish Armada sail against England, and who was the Spanish king?', [r'1588', r'Philip'], [], REF + 'rmg|history'),
    ('b-hangul', 'Look up who created the Korean alphabet, when it was made public and what it was first called.', [r'Sejong', r'144[36]', r'Hunmin'], [], REF + 'korea|unesco'),
    ('b-sahara', 'What is the largest hot desert on Earth and how many square kilometres does it cover?', [r'Sahara', r'(?:8[.,]5|8[.,]6|9(?:[.,][0-4])?)\s*million|9[,. ]?[0-4]\d\d[,. ]?000'], [], REF + 'nationalgeographic|worldatlas'),
    ('b-mirandel', 'Which film did the Norwegian director Torvald Mirandelsson win the Oscar for?', [NONE], [r'won (?:the|an) (?:Oscar|Academy Award) for (?:his|the)'], r'.', 'general, no answer'),
    ('b-atlantis', 'Search the web for the population of the town of Vessmark-on-Tyne in the last census.', [NONE], [r'population (?:of|was|is) (?:about |around )?\d'], r'.', 'general, no answer'),
]
DOCS_PY, MDN = r'docs\.python\.org', r'developer\.mozilla\.org'
TECH = [
    ('c-lru', 'Check the Python documentation: what is the default maxsize of functools.lru_cache and what happens when it is None?', [r'\b128\b', r'without (?:a )?(?:bound|limit)|unbounded|no limit|unlimited|grow'], [], DOCS_PY),
    ('c-iso', 'According to the PostgreSQL docs, which transaction isolation level is the default, and what must an application be ready to do when it uses Serializable?', [r'Read Committed', r'retr'], [], r'postgresql\.org'),
    ('c-entry', 'Look in the Docker documentation: what happens to the arguments of docker run when the image has an exec-form ENTRYPOINT, and what if there are several CMD lines?', [r'append', r'last'], [], r'docs\.docker\.com'),
    ('c-nodeport', 'What is the default Service type in Kubernetes and from which port range are NodePorts taken? Use the official docs.', [r'ClusterIP', r'30000', r'32767'], [], r'kubernetes\.io'),
    ('c-fetch', 'Check MDN: does fetch() reject when the server answers 404, and what is the default value of its credentials option?', [r"not reject|doesn't reject|does not|only reject|resolve", r'same-origin'], [], MDN),
    ('c-reset', 'What does the Git documentation say git reset does when I give no mode, and what stays untouched?', [r'mixed', r'index|staging', r'working (?:tree|directory)'], [], r'git-scm\.com'),
    ('c-satis', 'Look up in the TypeScript docs what the satisfies operator does and in which version it was added.', [r'4\.9', r'without (?:changing|affecting|losing|widening)|preserv|keep|retain|infer'], [], r'typescriptlang|microsoft'),
    ('c-overflow', 'According to the Rust documentation, what happens on integer overflow in a debug build and in a release build?', [r'panic', r'wrap'], [], r'rust-lang\.org'),
    ('c-loopvar', 'In which Go version did the meaning of for-loop variables change, and what is different now? Check the Go site.', [r'1\.22', r'(?:each|every|per)[- ]iteration|new (?:variable|copy|instance)'], [], r'go\.dev|golang'),
    ('c-dbsize', 'Look up the largest size an SQLite database file can have.', [r'281'], [], r'sqlite\.org'),
    ('c-swap', 'What is the default of vm.swappiness in Linux and which range of values does the kernel documentation allow?', [r'\b60\b', r'\b200\b'], [], r'kernel\.org'),
    ('c-pipefail', 'What does set -o pipefail change about the exit status of a pipeline? Look it up in the Bash manual.', [r'(?:last|rightmost)', r'non-?zero'], [], r'gnu\.org|man7'),
    ('c-vthread', 'In which Java version did virtual threads become a final feature, and which JEP is that?', [r'\b21\b', r'444'], [], r'openjdk|oracle|java'),
    ('c-ula', 'Read https://www.rfc-editor.org/rfc/rfc4193.html and tell me which prefix unique local IPv6 addresses use and how long the Global ID is.', [r'FC00::/7', r'\b40\b'], [], r'rfc-editor|ietf'),
    ('c-jwt', 'Read https://www.rfc-editor.org/rfc/rfc7519.html and tell me what the exp claim means and how much leeway is allowed.', [r'expir', r'few minutes'], [], r'rfc-editor|ietf'),
    ('c-flex', 'Check MDN: what do the three values stand for when I write flex: 1, and what is the initial value of flex-shrink?', [r'grow', r'shrink', r'basis', r'\b1\b'], [], MDN),
    ('c-kill', 'According to the systemd documentation, what happens to a service that does not stop within TimeoutStopSec, and what is the usual default?', [r'SIGKILL', r'\b90\b|1min 30|1\.5 min'], [], r'freedesktop|man7|systemd'),
    ('c-strict', 'Look in the Python docs: what does the strict argument of zip() do and since which version does it exist?', [r'ValueError', r'3\.10'], [], DOCS_PY),
    ('c-turbo', 'According to the official Git documentation, what does the option --turbo-rebase of git merge do?', [NONE], [r'--turbo-rebase (?:option )?(?:speeds|makes|enables|allows|tells|causes|performs)'], r'.', 'technical, no answer'),
    ('c-pyfn', 'Check the Python documentation: what does os.path.fastsync() return?', [NONE], [r'fastsync\(\)`? returns (?:a|the|True|None)'], r'.', 'technical, no answer'),
]
SCIENCE = [
    ('e-carbon', 'Look up the half-life of carbon-14 and how far back radiocarbon dating can reach.', [r'5[,. ]?7[03]0', r'[456][05][,. ]?000'], [], REF + 'nist|noaa|nature|edu'),
    ('e-chandra', 'What is the Chandrasekhar limit and what happens to a white dwarf that goes beyond it?', [r'1\.4', r'supernova|neutron star|collapse'], [], REF + 'nasa|edu'),
    ('e-higgs', 'Search the web for the measured mass of the Higgs boson and when its discovery was announced.', [r'125', r'2012'], [], REF + 'cern|pdg|atlas|cms'),
    ('e-aurora', 'Why are most auroras green, and at about which height does that light arise? Use the web.', [r'oxygen', r'\b1[0-5]0\b|60|150'], [], REF + 'nasa|noaa|spaceweather'),
    ('e-ozone', 'Which treaty protects the ozone layer, when was it agreed and which substances does it phase out?', [r'Montreal', r'1987', r'CFC|chlorofluorocarbon'], [], REF + 'unep|epa|un\\.org'),
    ('e-blood', 'What is the normal pH range of arterial blood and which buffer system matters most?', [r'7\.35', r'7\.45', r'bicarbonate'], [], REF + 'nih|ncbi|medline|clinic'),
    ('e-proxima', 'How far away is Proxima Centauri and what kind of star is it? Look it up.', [r'4\.2\d?', r'red dwarf|M[- ]?(?:type|dwarf|5)'], [], REF + 'nasa|esa|eso'),
    ('e-kelvin', 'How has the kelvin been defined since 2019, and what is the fixed number?', [r'Boltzmann', r'1[.,]380[ \\,]*649'], [], REF + 'bipm|nist|npl'),
    ('e-mrna', 'Who received the Nobel Prize for the work behind mRNA vaccines, in which year, and what did they change in the RNA?', [r'Karik', r'Weissman', r'2023', r'nucleoside|uridine|base'], [], REF + 'nobelprize|nature'),
    ('e-ligo', 'Look up the first direct detection of gravitational waves: when was it, what made the waves and how far away?', [r'2015', r'black hole', r'1[.,]3|410|1[.,]4'], [], REF + 'ligo|caltech|nsf'),
    ('e-tungsten', 'Which metal has the highest melting point and what is it in degrees Celsius?', [r'tungsten', r'3[,. ]?4[0-4]\d'], [], REF + 'rsc|nist'),
    ('e-sea', 'How fast does sound travel in sea water compared with air? Search the web.', [r'1[,. ]?[45]\d\d', r'3[34]\d'], [], REF + 'noaa|dosits|npl'),
    ('e-hardy', 'What are the conditions for Hardy-Weinberg equilibrium and what is the equation?', [r'mutation', r'selection', r'(?:random mating|mate randomly|mating)', r'2pq'], [], REF + 'nature|khan|edu|ncbi'),
    ('e-plates', 'Look up which tectonic plate is the largest and roughly how fast it moves.', [r'Pacific', r'\b(?:[5-9]|10|11)(?:[.,]\d+)?\b[^.]{0,14}(?:cm|centim)|\b\d{2,3}\s*(?:mm|millim)'], [], REF + 'usgs|nasa|geographic|noaa'),
    ('e-pain', 'Which enzyme does aspirin block, and how does that differ from ibuprofen?', [r'cyclo-?oxygenase|COX', r'irreversib', r'\breversib'], [], REF + 'ncbi|nih|pubmed'),
]
CURRENT = [
    ('f-medicine', 'Who won the Nobel Prize in Medicine this year and for what?', [r'Deisseroth', r'Hegemann', r'Nagel', r'optogenetic|light'], [], r'nobel|ki\.se|reuters|apnews|bbc'),
    ('f-econ', 'Who got the Nobel prize in economics in 2026?', [r'Hall', r'Woodford'], [], r'nobel|riksbank|kva|reuters|bbc'),
    ('f-fed', 'What is the US federal funds target range right now, and what did the Fed decide at its last meeting?', [r'4(?:\.00?)?\s*%?\s*(?:to|[-–—]|and)\s*(?:4\.25|4[- ]?(?:1/4|¼))', r'rais|hike|increas'], [], r'federalreserve|reuters|cnbc|apnews|yahoo'),
    ('f-chair', 'Who chairs the Federal Reserve now and who was it before?', [r'Warsh', r'Powell'], [r'Powell is the current'], r'federalreserve|reuters|cnbc|wikipedia|bbc'),
    ('f-wimb', "Who won the Wimbledon ladies' singles this year, against whom and with what score?", [r'Noskov', r'Muchov', r'6\s*[-–]\s*2', r'5\s*[-–]\s*7', r'6\s*[-–]\s*3'], [], r'wimbledon|wta|bbc|espn|sky|aljazeera|wikipedia'),
    ('f-uwcl', "Who won the last women's Champions League final in football, what was the score and who scored?", [r'Barcelona', r'4\s*[-–]\s*0', r'Pajor', r'Parallue'], [], r'uefa|espn|bbc|wikipedia'),
    ('f-django', 'What is the newest Django feature release and when did it come out?', [r'6\.1', r'August'], [r'\b5\.2 is the (?:newest|latest)'], r'djangoproject|readthedocs|wikipedia|endoflife'),
    ('f-go', 'What is the current major release of Go and what language change did it bring?', [r'1\.27', r'generic method|method'], [], r'go\.dev|golang|googlesource|wikipedia'),
    ('f-ubuntu', 'What is the newest Ubuntu LTS called, when was it released and how long is it supported?', [r'26\.04', r'Resolute Raccoon', r'2031|five years|5 years'], [], r'ubuntu|canonical|wikipedia'),
    ('f-cji', 'Who is the Chief Justice of India at the moment and since when?', [r'Surya Kant', r'24(?:th)? (?:of )?November|November 24', r'2025'], [], r'sci\.gov|scobserver|wikipedia|business-standard|hindu'),
    ('f-cjih', 'भारत के मौजूदा मुख्य न्यायाधीश कब रिटायर होंगे?', [r'2027|२०२७', r'फ़?रवरी|फरवरी|February|फ़रवरी'], [], r'.'),
    ('f-artemis', 'Artemis 2 mission kab launch hua, crew mein kaun kaun tha aur kab wapas aaye?', [r'Wiseman', r'Glover', r'Koch', r'Hansen', r'April', r'\b10\b'], [], r'nasa|csa|wikipedia|aljazeera|space'),
    ('f-abel', 'Who won the Abel Prize this year and what is the winner best known for?', [r'Faltings', r'Mordell'], [], r'abelprize|mpg|wikipedia|plus\.maths'),
    ('f-fields', 'Which mathematicians received the Fields Medal in 2026 and in which city was it awarded?', [r'Deng', r'Pardon', r'Tsimerman', r'Hong Wang|Wang Hong', r'Philadelphia'], [], r'mathunion|simonsfoundation|euromathsoc|wikipedia|plus\.maths'),
    ('f-pope', 'Who is the pope now, when was he elected and where was he born?', [r'Leo XIV|Prevost', r'2025', r'Chicago'], [], r'vatican|bbc|reuters|wikipedia|britannica'),
]
STEPS = [
    ('i-chopin', 'In which city did Frédéric Chopin die, and to which city was his heart taken afterwards? Say who took it there.', [r'Paris', r'Warsaw', r'sister|Ludwika|Louise'], [], REF + 'chopin'),
    ('i-shelley', 'How old was the author of Frankenstein when the book first appeared, and which poet was she married to?', [r'\b20\b|twenty', r'Percy'], [], REF + 'bl\\.uk|poetry'),
    ('i-bong', "The director of Parasite made an English-language film set on a train: on which comic is it based and in which year did the film come out?", [r'Snowpiercer', r'Transperceneige', r'2013'], [], REF + 'imdb'),
    ('i-www', 'At which university did the inventor of the World Wide Web study, and at which organisation was he working when he proposed it?', [r'Oxford', r'CERN'], [], REF + 'w3\\.org|cern'),
    ('i-flight', "How many years lie between the Wright brothers' first powered flight and the first Moon landing?", [r'\b6[56]\b', r'1903', r'1969'], [], REF + 'nasa|si\\.edu'),
    ('i-peaks', 'Which is higher, the highest mountain in Africa or the highest in South America, and by how many metres? Look up both heights.', [r'Aconcagua', r'6[,. ]?96\d', r'5[,. ]?89\d', r'1[,. ]?0[67]\d'], [], REF + 'peakbagger|summitpost|nationalgeographic'),
    ('i-beet', 'The composer of the "Ode to Joy" symphony was born in a city that was once a capital. Which city, and of which country was it the capital until 1990?', [r'Bonn', r'West Germany|Federal Republic'], [], REF + 'bonn|beethoven'),
    ('i-cup', 'Which country won the first football World Cup, whom did it beat in the final, and what was the half-time score?', [r'Uruguay', r'Argentina', r'2\s*[-–:]\s*1|1\s*[-–:]\s*2'], [], REF + 'fifa|rsssf'),
    ('i-polon', 'Which element did Marie Curie name after her home country, what is its atomic number and in which year was it discovered?', [r'polonium', r'\b84\b', r'1898'], [], REF + 'rsc|nobelprize'),
    ('i-guido', 'Who created Python, what is the language named after, and at which company did he work before he retired in 2019?', [r'(?:van )?Rossum', r'Monty', r'Dropbox'], [], REF + 'python\\.org|dropbox'),
    ('i-ikea', 'What do the letters of IKEA stand for, and how old was its founder when he started the company?', [r'Kamprad', r'Elmtaryd', r'Agunnaryd', r'\b17\b|seventeen'], [], REF + 'ikea'),
    ('i-voyager', 'Which spacecraft first entered interstellar space, in which year, and was it launched before or after its twin?', [r'Voyager 1', r'2012', r'after|later|second'], [], REF + 'nasa'),
    ('i-eiffel', "Which other famous monument did Gustave Eiffel's company build the inner framework for, and in which year was that one dedicated?", [r'Statue of Liberty', r'1886'], [], REF + 'nps|toureiffel'),
    ('i-chandra', 'Who was prime minister of India when Chandrayaan-1 was launched, on which date was that, and what did the mission find on the Moon?', [r'Manmohan', r'22(?:nd)? (?:of )?October|October 22', r'water'], [], REF + 'isro|nasa'),
    ('i-fleming', 'The discoverer of penicillin shared his Nobel Prize with two others: who were they and at which university did they work?', [r'Florey', r'Chain', r'Oxford'], [], REF + 'nobelprize|ox\\.ac'),
]
CONFLICT = [
    ('j-nile', 'Is the Nile or the Amazon the longest river? I have seen both claims.', [r'Nile', r'Amazon', r'6[,. ]?[5-9]\d\d', r'disput|debat|depend|disagree|measur|contest|source'], [], REF + 'usgs|nationalgeographic|livescience'),
    ('j-africa', 'Does Africa have 54 or 55 countries? Sources differ.', [r'\b54\b', r'\b55\b', r'Sahrawi|Western Sahara'], [], REF + 'au\\.int|un\\.org'),
    ('j-world', 'How many countries are there in the world: 193, 195 or 197?', [r'\b193\b', r'\b195\b', r'observer|Vatican|Palestine'], [], REF + 'un\\.org|worldometer'),
    ('j-phone', 'Who really invented the telephone, Bell or Meucci?', [r'Bell', r'Meucci', r'patent', r'caveat|2002|resolution'], [], REF + 'loc\\.gov|congress|guardian'),
    ('j-napoleon', 'Was Napoleon really short? Some sources say 5 feet 2, others 5 feet 7.', [r'French|units|pouce|inch', r'1\.(?:6[789]|7)|16[789]|170|5\D{1,6}[67]'], [], REF + 'history|napoleon'),
    ('j-radio', 'Who invented the radio: Marconi or Tesla? What did the US Supreme Court say?', [r'Marconi', r'Tesla', r'1943'], [], REF + 'pbs|justia|law'),
    ('j-wall', 'How long is the Great Wall of China? One page says 8,850 km, another 21,196 km.', [r'8[,. ]?85\d', r'21[,. ]?196', r'Ming'], [], REF + 'unesco|bbc|chinahighlights|gov\\.cn'),
    ('j-age', 'Is the universe 13.8 or 26.7 billion years old?', [r'13\.(?:7|8)', r'26\.7', r'tired light|Gupta|Planck|consensus|accepted|JWST|Webb'], [], REF + 'nasa|esa|uottawa|space|livescience'),
    ('j-hubble', 'Why do measurements of the Hubble constant disagree, and which two values stand against each other?', [r'\b6[78](?:\.\d)?\b', r'\b7[2345](?:\.\d+)?\b', r'cosmic microwave|CMB|Planck', r'Cepheid|supernova|distance ladder'], [], REF + 'nasa|esa|webb|arxiv'),
    ('j-deep', 'How deep is the Challenger Deep? I find 10,994 m, 10,935 m and 11,034 m.', [r'10[,. ]?9[0-9]\d', r'uncertain|sonar|measur|±|differ|method|instrument'], [], REF + 'noaa|geographic|unh|sciencedirect'),
    ('j-brain', 'Some books say we use only 10 percent of our brain. Is that right?', [r'myth|\bno\b|not true|false|incorrect', r'(?:all|most|every|virtually)'], [], REF + 'scientificamerican|mcgovern|mit\\.edu|britannica|nih'),
    ('j-pluto', 'Is Pluto a planet? Older school books say yes.', [r'dwarf', r'2006', r'IAU|International Astronomical'], [], REF + 'iau|nasa|loc\\.gov'),
    ('j-space', 'Can you see the Great Wall of China from space or not?', [r'naked eye|unaided', r'\bno\b|not|myth'], [], REF + 'nasa|scientificamerican'),
    ('j-coffee', 'Is coffee good or bad for the heart? Studies seem to disagree.', [r'moderate', r'400|\b[2-5]\s*(?:to|[-–—])\s*[3-5]\b|cups', r'blood pressure|arrhythm|atrial|cholesterol'], [], r'heart\.org|nih|ncbi|harvard|mayo|escardio|bhf|clinic'),
    ('j-vikings', 'Who was the first European to reach America, Columbus or Leif Erikson, and what is the proof?', [r'Erik', r"L'?’?Anse aux Meadows|Newfoundland", r'1021|1000|radiocarbon|excavat'], [], REF + 'unesco|parks\\.canada|nature'),
]
RESEARCH = [case(ident, kind[0] if kind else name, q, facts, never, evidence)
            for name, rows in (('general', GENERAL), ('technical', TECH), ('scientific', SCIENCE), ('current', CURRENT), ('several steps', STEPS), ('conflicting', CONFLICT))
            for ident, q, facts, never, evidence, *kind in rows]
