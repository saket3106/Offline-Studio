"""Do the chosen passages of a LONG file hold the answer when the question comes in another language? (2026-12-19)

One made-up handbook of 16 subjects in English, Hindi and Marathi, every copy with its own figures, about 60 pages with
look-alike filler. Each subject is asked in English, Hindi, Marathi and Hindi in Latin letters; and with two editions
attached, each question names one of them. Counted without a model answer: the sentence with the figure has to be in the
text the model would get, and the page it stands on has to be among the pages read. The first eight subjects (dev) may be
looked at while working, the last eight (held) only count. Written before any change.

    python benchmarks/document_languages.py [--split dev|held] [--planner] [--verbose]"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[2]

# subject: (sentence per language with {n}), (question per language: en, hi, mr, hi in Latin letters)
FACTS = [
    ({"en": "Guests who cancel a hall booking late pay a fee of {n} rupees.", "hi": "हॉल की बुकिंग देर से रद्द करने पर {n} रुपये शुल्क लगता है।", "mr": "सभागृहाचे आरक्षण उशिरा रद्द केल्यास {n} रुपये शुल्क लागते."},
     ("What does it cost to call off the hall at the last minute?", "आखिरी समय में हॉल की बुकिंग कैंसिल करने पर कितना पैसा कटेगा?", "शेवटच्या क्षणी सभागृहाचे बुकिंग रद्द केले तर किती पैसे जातील?", "hall ki booking late cancel karne par kitna paisa lagega?")),
    ({"en": "The night watchman receives a monthly wage of {n} rupees.", "hi": "रात के चौकीदार का मासिक वेतन {n} रुपये है।", "mr": "रात्रीच्या पहारेकऱ्याचा मासिक पगार {n} रुपये आहे."},
     ("How much is the night guard paid each month?", "रात की पहरेदारी करने वाले को हर महीने कितनी तनख्वाह मिलती है?", "रात्री पहारा देणाऱ्याला दरमहा किती वेतन मिळते?", "raat ke chowkidar ko har mahine kitni salary milti hai?")),
    ({"en": "The water tank on the roof holds {n} litres.", "hi": "छत पर लगी पानी की टंकी की क्षमता {n} लीटर है।", "mr": "छतावरील पाण्याच्या टाकीची क्षमता {n} लिटर आहे."},
     ("What is the capacity of the tank on top of the building?", "छत वाली टंकी में कितना पानी आता है?", "गच्चीवरच्या टाकीत किती पाणी मावते?", "chhat wali tanki mein kitna paani aata hai?")),
    ({"en": "Every member may borrow {n} books from the reading room.", "hi": "हर सदस्य वाचनालय से {n} किताबें ले जा सकता है।", "mr": "प्रत्येक सभासद वाचनालयातून {n} पुस्तके नेऊ शकतो."},
     ("How many books am I allowed to take home?", "मैं घर कितनी पुस्तकें ले जा सकता हूँ?", "मला घरी किती पुस्तके नेता येतील?", "main ghar kitni kitabein le ja sakta hoon?")),
    ({"en": "The lift was last inspected {n} days ago and carries six people.", "hi": "लिफ्ट की आखिरी जाँच {n} दिन पहले हुई थी और उसमें छह लोग जा सकते हैं।", "mr": "लिफ्टची शेवटची तपासणी {n} दिवसांपूर्वी झाली आणि तिच्यात सहा जण जाऊ शकतात."},
     ("When was the elevator checked the last time?", "लिफ्ट का पिछला निरीक्षण कब हुआ था?", "लिफ्ट शेवटची कधी तपासली होती?", "lift ki pichhli jaanch kab hui thi?")),
    ({"en": "The kitchen prepares {n} meals for the festival.", "hi": "रसोई त्योहार के लिए {n} लोगों का भोजन बनाती है।", "mr": "स्वयंपाकघर उत्सवासाठी {n} जणांचे जेवण बनवते."},
     ("For how many people is food cooked during the festival?", "उत्सव में कितने लोगों का खाना बनता है?", "सणाच्या वेळी किती लोकांचा स्वयंपाक होतो?", "tyohar mein kitne logon ka khana banta hai?")),
    ({"en": "Parking a car in the courtyard costs {n} rupees per day.", "hi": "आँगन में कार खड़ी करने का किराया {n} रुपये प्रतिदिन है।", "mr": "अंगणात गाडी उभी करण्याचे भाडे दररोज {n} रुपये आहे."},
     ("What do I pay to leave my vehicle in the yard?", "गाड़ी पार्क करने का एक दिन का कितना लगता है?", "वाहन लावण्यासाठी एका दिवसाचे किती पैसे लागतात?", "gaadi park karne ka ek din ka kitna lagta hai?")),
    ({"en": "The school for adults has {n} pupils this year.", "hi": "इस साल प्रौढ़ पाठशाला में {n} विद्यार्थी हैं।", "mr": "यंदा प्रौढ शाळेत {n} विद्यार्थी आहेत."},
     ("How many students attend the adult classes?", "बड़ों की पढ़ाई वाली कक्षा में कितने छात्र हैं?", "मोठ्यांच्या वर्गात किती मुले शिकतात?", "badon ki school mein kitne students hain?")),
    # held
    ({"en": "The generator burns {n} litres of diesel in a week.", "hi": "जनरेटर एक सप्ताह में {n} लीटर डीज़ल खाता है।", "mr": "जनरेटर आठवड्याला {n} लिटर डिझेल वापरतो."},
     ("How much fuel does the backup power machine need weekly?", "बिजली जाने पर चलने वाली मशीन में हफ्ते का कितना ईंधन लगता है?", "वीज गेल्यावर चालणाऱ्या यंत्राला आठवड्यात किती इंधन लागते?", "generator mein hafte ka kitna diesel lagta hai?")),
    ({"en": "The doctor's visit for the elderly is paid with {n} rupees.", "hi": "बुज़ुर्गों के लिए डॉक्टर के दौरे पर {n} रुपये दिए जाते हैं।", "mr": "ज्येष्ठांसाठी डॉक्टरांच्या भेटीचे {n} रुपये दिले जातात."},
     ("How much money goes to the physician who sees old people?", "वृद्ध लोगों को देखने वाले चिकित्सक को कितने पैसे मिलते हैं?", "वृद्धांना तपासणाऱ्या वैद्याला किती रक्कम मिळते?", "buzurgon ko dekhne wale doctor ko kitne paise milte hain?")),
    ({"en": "The garden has {n} mango trees along the wall.", "hi": "बगीचे में दीवार के साथ {n} आम के पेड़ हैं।", "mr": "बागेत भिंतीलगत {n} आंब्याची झाडे आहेत."},
     ("How many fruit trees grow in the garden?", "बाग में फलों के कितने वृक्ष हैं?", "बगिच्यात फळझाडे किती आहेत?", "bageeche mein aam ke kitne ped hain?")),
    ({"en": "A lost key is replaced for {n} rupees.", "hi": "खोई हुई चाबी के बदले नई चाबी {n} रुपये में मिलती है।", "mr": "हरवलेल्या किल्लीच्या बदल्यात नवीन किल्ली {n} रुपयांना मिळते."},
     ("I can't find my key; what will a new one cost?", "चाबी गुम हो गई तो दूसरी कितने की बनेगी?", "चावी हरवली तर दुसरी कितीला मिळेल?", "chaabi kho gayi to nayi kitne ki milegi?")),
    ({"en": "The music group practises in a room for {n} persons.", "hi": "संगीत मंडली {n} लोगों वाले कमरे में अभ्यास करती है।", "mr": "संगीत मंडळ {n} जणांच्या खोलीत सराव करते."},
     ("How big is the room where the band rehearses?", "गाने-बजाने वालों का रियाज़ का कमरा कितने लोगों का है?", "गाणाऱ्यांच्या सरावाची खोली किती लोकांची आहे?", "sangeet wale jis kamre mein practice karte hain usme kitne log aate hain?")),
    ({"en": "Repairs to the gate came to {n} rupees.", "hi": "मुख्य द्वार की मरम्मत पर {n} रुपये खर्च हुए।", "mr": "मुख्य दरवाजाच्या दुरुस्तीवर {n} रुपये खर्च झाले."},
     ("What was spent on fixing the entrance?", "गेट ठीक कराने में कितना पैसा लगा?", "फाटक नीट करायला किती खर्च आला?", "gate ki repair mein kitna kharcha aaya?")),
    ({"en": "The first-aid box is refilled every {n} days.", "hi": "प्राथमिक उपचार पेटी हर {n} दिन में फिर से भरी जाती है।", "mr": "प्रथमोपचार पेटी दर {n} दिवसांनी पुन्हा भरली जाते."},
     ("How often are the bandages and medicines restocked?", "दवा और पट्टी का डिब्बा कितने दिनों में भरा जाता है?", "औषधे आणि पट्ट्यांचा डबा किती दिवसांनी भरतात?", "first aid ka dabba kitne din mein bhara jaata hai?")),
    ({"en": "The bus to the temple leaves with {n} seats.", "hi": "मंदिर जाने वाली बस में {n} सीटें हैं।", "mr": "मंदिराला जाणाऱ्या बसमध्ये {n} आसने आहेत."},
     ("How many people fit on the coach to the shrine?", "मंदिर की बस में कितने लोग बैठ सकते हैं?", "देवळाच्या गाडीत किती लोक बसू शकतात?", "mandir wali bus mein kitne log baith sakte hain?")),
]
FILLER = {
    "en": ["The committee looked at {a} and {b} again and kept the earlier rule.", "Questions about {a} go to the office, which answers within a few working days.", "In past years {a} was handled together with {b}, which led to delays.",
           "Anyone responsible for {a} writes a short note after each change.", "The costs of {a} are listed in the yearly overview and are not repeated here."],
    "hi": ["समिति ने {a} और {b} पर फिर विचार किया और पुराना नियम बनाए रखा।", "{a} के बारे में प्रश्न कार्यालय से पूछे जाएँ, जो कुछ कार्य दिवसों में उत्तर देता है।", "पिछले वर्षों में {a} का काम {b} के साथ होता था, जिससे देरी होती थी।",
           "{a} के लिए ज़िम्मेदार व्यक्ति हर बदलाव के बाद एक छोटी टिप्पणी लिखता है।", "{a} के खर्च वार्षिक विवरण में दिए हैं और यहाँ दोहराए नहीं गए।"],
    "mr": ["समितीने {a} आणि {b} यांवर पुन्हा विचार केला आणि जुना नियम कायम ठेवला.", "{a} बद्दलचे प्रश्न कार्यालयाला विचारावेत, ते काही कामकाजाच्या दिवसांत उत्तर देते.", "मागील वर्षांत {a} चे काम {b} सोबत होत असे, त्यामुळे उशीर होत असे.",
           "{a} साठी जबाबदार व्यक्ती प्रत्येक बदलानंतर एक छोटी नोंद लिहिते.", "{a} चा खर्च वार्षिक अहवालात दिला आहे आणि येथे पुन्हा दिलेला नाही."]}
THINGS = {"en": ["the notice board", "the cleaning plan", "the guest list", "the store room", "the letter box", "the annual fair", "the chairs", "the sound system", "the side entrance", "the visitors' book"],
          "hi": ["सूचना पट्ट", "सफ़ाई की योजना", "अतिथि सूची", "भंडार कक्ष", "डाक पेटी", "वार्षिक मेला", "कुर्सियाँ", "ध्वनि यंत्र", "बगल का प्रवेश", "आगंतुक पुस्तिका"],
          "mr": ["सूचना फलक", "स्वच्छतेची योजना", "पाहुण्यांची यादी", "भांडार खोली", "टपाल पेटी", "वार्षिक जत्रा", "खुर्च्या", "ध्वनी यंत्रणा", "बाजूचे प्रवेशद्वार", "अभ्यागत वही"]}
ASKED = ("en", "hi", "mr", "latin")


def handbook(language, seed, pages=60):
    """(text, metadata with the page map, [(figure, page) per subject])"""
    rng = random.Random(seed)
    homes = rng.sample(range(2, pages), len(FACTS)); numbers = rng.sample(range(1103, 9871), len(FACTS))
    text, page_map = "", []
    for page in range(1, pages + 1):
        lines = [rng.choice(FILLER[language]).format(a=a, b=b) for a, b in (rng.sample(THINGS[language], 2) for _ in range(13))]
        if page in homes:
            at = homes.index(page); lines.insert(rng.randrange(len(lines)), FACTS[at][0][language].format(n=numbers[at]))
        start = len(text); text += " ".join(lines) + "\n\n"
        page_map.append({"page": page, "start": start, "end": len(text)})
    return text, {"pages": pages, "page_map": page_map}, list(zip(numbers, homes))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--split"); parser.add_argument("--planner", action="store_true"); parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--budget", type=int, default=9000); args = parser.parse_args()
    import rag_engine
    from knowledge_engine import LocalEmbedding
    folder = ROOT / "Models/Embedding/all-MiniLM-L6-v2"; encoder = LocalEmbedding(str(next(folder.rglob("*.onnx"))), str(next(folder.rglob("vocab.txt"))))
    rag_engine.document_encoder = lambda: encoder
    subjects = range(0, 8) if args.split == "dev" else range(8, 16) if args.split == "held" else range(16)
    plan = None
    if args.planner:
        import threading
        from bench_conversation import Runner
        from intelligence_host import file_searches
        run = Runner(ROOT / "Models/Chat/Qwen3.5-9B-Q4_K_M.gguf", 16384); run.backend.new_chat(); run.ask("Hello")
        plan = lambda question, files: [question, *file_searches(run.backend.engines, question, [(name, text) for name, text, _ in files], "", threading.Event())]
    score, times = {}, []
    books = {language: handbook(language, 40 + i) for i, language in enumerate(("en", "hi", "mr"))}
    second = {language: handbook(language, 80 + i) for i, language in enumerate(("en", "hi", "mr"))}
    for language, (text, meta, facts) in books.items():
        for at in subjects:
            for asked, question in zip(ASKED, FACTS[at][1]):
                number, page = facts[at]; seen = {}; started = time.perf_counter()
                queries = plan(question, [("handbook.pdf", text, meta)]) if plan else question
                context = rag_engine.document_evidence([("handbook.pdf", text, meta)], queries, args.budget, seen)
                times.append((time.perf_counter() - started) * 1000)
                good = str(number) in context; paged = page in (seen["document_coverage"][0].get("pages") or [])
                cell = score.setdefault(f"{language} file, asked in {asked}", [0, 0, 0]); cell[0] += good; cell[1] += paged; cell[2] += 1
                if args.verbose and not good: print("MISS", language, asked, "|", question, "|", queries if plan else "")
        # Two editions of the same handbook: the figure of the edition the question names has to be there, under its own name.
        for at in subjects:
            number = second[language][2][at][0]; question = f"{FACTS[at][1][0 if language == 'en' else 1 if language == 'hi' else 2]} (handbook-2025.pdf)"
            files = [("handbook-2024.pdf", text, meta), ("handbook-2025.pdf", *second[language][:2])]
            context = rag_engine.document_evidence(files, plan(question, files) if plan else question, args.budget)
            own = context.partition("[Source: handbook-2025.pdf")[2] or context.partition("Coverage: handbook-2025.pdf")[2]
            cell = score.setdefault(f"{language}, two editions", [0, 0, 0]); cell[0] += str(number) in own; cell[2] += 1
    for name, (good, paged, count) in score.items(): print(f"{name:32} {good}/{count}" + (f"   page {paged}/{count}" if "two" not in name else ""))
    total = [sum(row[i] for row in score.values()) for i in (0, 2)]
    print(json.dumps({"split": args.split or "all", "found": f"{total[0]}/{total[1]}", "median_ms": round(sorted(times)[len(times) // 2])}))


if __name__ == "__main__": main()
