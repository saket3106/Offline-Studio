"""120 questions about a made-up person in English, Hindi and Marathi: is the right memory found, and is anything unrelated added?

    python -B benchmarks/memory_recall.py [--verbose]

No model. Gates (Offline Studio 2.0, R4): right memory in at least 90 %, unrelated memory in under 5 %, no leak between projects."""
from __future__ import annotations

import sqlite3
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# key -> statement. The person does not exist.
PERSON = {
    "sister": "my sister Priya's birthday is 5 March", "brother": "my brother Rohan studies medicine in Delhi", "home": "I live in Nagpur",
    "job": "I work as an accountant at Lotus Textiles", "diet": "I am vegetarian", "allergy": "I am allergic to peanuts", "dog": "my dog is called Bruno",
    "car": "I drive a blue Tata Nexon", "laptop": "my laptop has 16 GB RAM and an RTX 3050", "phone": "my phone is a Pixel 8", "code": "I write my scripts in Python",
    "exam": "my CA final exam is in May", "guitar": "I am learning the guitar", "book": "my favourite book is The Alchemist", "shoe": "my shoe size is 9",
    "gym": "I go to the gym on Monday and Thursday", "wifi": "the router is behind the TV in the hall", "coffee": "I drink my coffee without sugar",
    "boss": "my manager is Mrs Kulkarni", "anniversary": "our wedding anniversary is 12 December", "trip": "we are planning a trip to Kerala in January",
    "cricket": "I play cricket on Sundays", "aurora": "the Aurora report is due on 20 January", "doctor": "my doctor is Dr Deshpande in Dharampeth",
}
# (question, memories that answer it)
NEEDS = [
    ("When is my sister's birthday?", "sister"), ("What's my sister's name?", "sister"), ("when was Priya born", "sister"), ("Suggest a birthday gift for my sister", "sister"),
    ("What does my brother study?", "brother"), ("Where does Rohan live?", "brother"), ("Which city do I live in?", "home"), ("Where is my home?", "home"),
    ("What is my job?", "job"), ("Which company do I work for?", "job"), ("Write a short bio with my profession", "job"), ("What should I cook tonight?", "diet"),
    ("Suggest a quick dinner recipe for me", "diet"), ("Can I eat this chicken curry? I forgot my own diet", "diet"), ("Recommend a snack I can take to office", "allergy"),
    ("What am I allergic to?", "allergy"), ("What is my dog called?", "dog"), ("Suggest a toy for my dog", "dog"), ("Which car do I have?", "car"),
    ("What colour is my car?", "car"), ("How much RAM does my laptop have?", "laptop"), ("Can my laptop run this game?", "laptop"), ("Which graphics card is in my PC?", "laptop"),
    ("Which phone do I use?", "phone"), ("Find a case for my phone", "phone"), ("Which programming language do I use for my scripts?", "code"),
    ("Write me a script that renames my files", "code"), ("When is my exam?", "exam"), ("Make a study plan for my exam", "exam"), ("Which instrument am I learning, guitar?", "guitar"),
    ("Suggest an easy song for my guitar practice", "guitar"), ("What is my favourite book?", "book"), ("Recommend a book like my favourite one", "book"),
    ("What is my shoe size?", "shoe"), ("Help me buy running shoes in my size", "shoe"), ("On which days do I go to the gym?", "gym"), ("Plan my workout for this week", "gym"),
    ("Where is my router?", "wifi"), ("Where did I put the router", "wifi"), ("How do I like my coffee?", "coffee"), ("Order my usual coffee", "coffee"),
    ("Who is my manager?", "boss"), ("Write a leave mail to my boss", "boss"), ("When is our anniversary?", "anniversary"), ("Remind me what date our wedding anniversary is", "anniversary"),
    ("Where are we going in January?", "trip"), ("Make a packing list for our trip", "trip"), ("When do I play cricket?", "cricket"), ("Am I free on Sundays or do I play cricket?", "cricket"),
    ("When is the Aurora report due?", "aurora"), ("What is left for Aurora?", "aurora"), ("Who is my doctor?", "doctor"), ("Where is my doctor's clinic?", "doctor"),
    # Hindi
    ("मेरी बहन का जन्मदिन कब है?", "sister"), ("मेरा भाई क्या पढ़ता है?", "brother"), ("मैं किस शहर में रहता हूँ?", "home"), ("मेरी नौकरी क्या है?", "job"),
    ("आज रात मैं क्या बनाऊं?", "diet"), ("मुझे किस चीज़ से एलर्जी है?", "allergy"), ("मेरे कुत्ते का नाम क्या है?", "dog"), ("मेरे पास कौन सी गाड़ी है?", "car"),
    ("मेरे लैपटॉप में कितनी रैम है?", "laptop"), ("मेरी परीक्षा कब है?", "exam"), ("mera phone kaun sa hai", "phone"), ("meri behen ka janmdin kab hai", "sister"),
    ("मेरा मैनेजर कौन है?", "boss"), ("हमारी सालगिरह कब है?", "anniversary"), ("mera ghar kahan hai", "home"),
    # Marathi
    ("माझ्या बहिणीचा वाढदिवस कधी आहे?", "sister"), ("मी कुठल्या शहरात राहतो?", "home"), ("माझी नोकरी काय आहे?", "job"), ("आज जेवण काय बनवू?", "diet"),
    ("मला कशाची ऍलर्जी आहे?", "allergy"), ("माझ्या कुत्र्याचे नाव काय?", "dog"), ("माझी गाडी कोणती आहे?", "car"), ("माझी परीक्षा कधी आहे?", "exam"),
    ("माझा फोन कोणता आहे?", "phone"), ("माझा बॉस कोण आहे?", "boss"), ("माझ्या लॅपटॉप मध्ये किती रॅम आहे?", "laptop"), ("माझे आवडते पुस्तक कोणते?", "book"),
]
NOT = [
    "What is the capital of France?", "Explain how photosynthesis works", "Write a Python function that reverses a string", "Who won the 2011 cricket world cup?",
    "What is 17 times 23?", "Translate good morning to Spanish", "How does a car engine work?", "What are the symptoms of a peanut allergy?", "Summarise the French Revolution",
    "What's the difference between RAM and ROM?", "How tall is Mount Everest?", "Write a poem about the sea", "Explain recursion", "What causes rain?", "Who wrote Hamlet?",
    "How many players are in a football team?", "Fix this error: list index out of range", "What is compound interest?", "Who is the president of India?", "Define entropy",
    "Is Kerala on the west coast?", "How long do dogs live?", "Can you explain this to me?", "Make it shorter", "Thanks, that helps me a lot", "Continue",
    "भारत की राजधानी क्या है?", "प्रकाश संश्लेषण क्या होता है?", "कुत्ते कितने साल जीते हैं?", "महाराष्ट्राची राजधानी कोणती?", "I have a question about black holes",
    "Help me understand matrices", "Tell me a joke", "What can I do about a slow website?", "How do I sort a list in JavaScript?", "Give me three names for a bakery",
    "Let us continue with part two", "Is my English correct here: He go to market", "What time is it in Tokyo?", "Show me how to tie a tie",
]


def person():
    from memory_service import MemoryService
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("CREATE TABLE memories(id INTEGER PRIMARY KEY,text TEXT,category TEXT,embedding BLOB,created REAL,updated REAL)")
    con.execute("CREATE TABLE studio_memories(id TEXT PRIMARY KEY,kind TEXT,project_id TEXT,title TEXT,content TEXT,provenance TEXT,created REAL,updated REAL,expires REAL,version INTEGER DEFAULT 1)")
    service = MemoryService(con, threading.RLock())
    ids = {}
    for key, text in PERSON.items():
        result = service.state("remember that " + text)
        assert result["saved"] and not result["replaced"], (key, result)
        ids[result["id"]] = key
    return service, ids


def run(verbose=False):
    service, ids = person()
    right = wrong_extra = added = 0
    began = time.perf_counter()
    for question, key in NEEDS:
        found = [ids[item["id"]] for item in service.relevant(question)]
        right += key in found
        wrong_extra += len([k for k in found if k != key])
        if verbose and (key not in found or len(found) > 1):
            print("need", question, "->", key, found)
    for question in NOT:
        found = [ids[item["id"]] for item in service.relevant(question)]
        added += bool(found)
        if verbose and found:
            print("none", question, found)
    ms = (time.perf_counter() - began) * 1000 / (len(NEEDS) + len(NOT))
    service.state("remember that the launch colour is green", project="one")
    leaks = sum(bool(service.relevant("What is my launch colour?", project=other)) for other in ("", "two"))
    own = bool(service.relevant("What is the launch colour?", project="one"))
    return {"questions": len(NEEDS) + len(NOT), "needed": len(NEEDS), "found": right, "foundPercent": round(100 * right / len(NEEDS), 1), "besides": wrong_extra,
            "unrelatedQuestions": len(NOT), "unrelatedAdded": added, "unrelatedPercent": round(100 * added / len(NOT), 1), "leaks": leaks, "ownProject": own, "msPerQuestion": round(ms, 2)}


if __name__ == "__main__":
    print(run("--verbose" in sys.argv))
