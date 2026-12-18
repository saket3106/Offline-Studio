"""The order in which a page's passages fit a question: by shared words and by meaning, joined.

Words find names, numbers and exact terms; meaning finds the passage that answers in other words ("half is gone after" for
"half-life"). Neither replaces the other, so the two orders are joined by reciprocal rank, as Knowledge search does. Measured on
real pages (benchmarks/retrieval_bench.py, 2026-12-19): meaning alone is no better than words, both together are.

The encoder is the one Knowledge already uses: 37 MB on the processor, loaded on demand, freed after 90 seconds. Without it,
short of memory, after its time is used up, or for a question it cannot read, the order by words stands alone."""
from __future__ import annotations

import math
import re
import time

from knowledge_engine import tokens

MOST=48  # passages of one page that are compared by meaning
CLIP=900  # characters of a passage the encoder reads (it stops at 256 tokens)
K=20  # reciprocal rank: how fast the weight of a place falls
SECONDS=8.0  # for all pages of one request


def word_order(blocks,words):
    """(order, scores), best first. A word counts more the rarer it is on this page."""
    from intelligence_engine import word_stem
    words={word_stem(word) for word in words};sets=[{word_stem(word) for word in tokens(re.sub(r'(?<=[a-z])[-_=](?=[A-Za-z])',' ',block)+' '+block)} for block in blocks];count={}
    for found in sets:
        for word in found&words:count[word]=count.get(word,0)+1
    weight={word:math.log(1+len(blocks)/number) for word,number in count.items()};score=[sum(weight[word] for word in found&words) for found in sets]
    return sorted(range(len(blocks)),key=lambda i:(-score[i],i)),score


def candidates(blocks,by_words,score,most=MOST):
    """The passages worth comparing by meaning: those that share words, then an even sample of the others."""
    if len(blocks)<=most:return list(range(len(blocks)))
    picked=[i for i in by_words if score[i]>0][:most*2//3];known=set(picked);rest=[i for i in range(len(blocks)) if i not in known]
    step=len(rest)/(most-len(picked));return sorted(known|{rest[int(n*step)] for n in range(most-len(picked))})


def fuse(*orders,k=K):
    """Reciprocal rank of several orders of the same things."""
    total={}
    for order in orders:
        for place,item in enumerate(order):total[item]=total.get(item,0)+1/(k+place+1)
    return sorted(total,key=lambda item:(-total[item],item))


def readable(text):
    """The encoder knows Latin script only: a Hindi question is ranked by the English search words that found the page."""
    letters=[char for char in str(text) if char.isalpha()]
    return len(letters)>=3 and sum(char<'\u0250' for char in letters)>=.7*len(letters)


class PassageRanker:
    """One research run's ranking. `embedding` is a knowledge_engine.LocalEmbedding, or None for words alone."""
    def __init__(self,embedding=None,seconds=SECONDS):
        self.embedding=embedding;self.left=self.limit=seconds;self.known={};self.compared=0;self.error=''
    @property
    def seconds(self):return round(self.limit-self.left,1)
    @property
    def active(self):return self.embedding is not None and self.left>0
    def likeness(self,questions,texts):
        """How close each text is to the nearest of the questions (-1 to 1), or None when meaning cannot be used."""
        questions=[question for question in dict.fromkeys(questions) if readable(question)]
        if not self.active or not questions or not texts:return None
        import numpy as np
        started=time.perf_counter()
        try:
            new=[question for question in questions if question not in self.known]
            if new:self.known.update(zip(new,np.asarray(self.embedding.encode_batch(new,8),dtype=np.float32)))
            places=sorted(range(len(texts)),key=lambda i:len(texts[i]));vectors=np.zeros((len(texts),len(self.known[questions[0]])),dtype=np.float32)
            vectors[places]=self.embedding.encode_batch([texts[i][:CLIP] for i in places],16)  # alike lengths together: no work on padding
            self.compared+=len(texts);return (vectors@np.stack([self.known[question] for question in questions]).T).max(axis=1)
        except InterruptedError:raise
        except Exception as exc:self.error=str(exc)[:200];self.embedding=None;return None
        finally:self.left-=time.perf_counter()-started
    def order(self,questions,blocks,words):
        by_words,score=word_order(blocks,words)
        if len(blocks)<2:return by_words
        picked=candidates(blocks,by_words,score);like=self.likeness(questions,[blocks[i] for i in picked])
        if like is None:return None  # fitting_passages keeps its own order
        by_meaning=[picked[n] for n in sorted(range(len(picked)),key=lambda n:(-like[n],n))]
        joined=fuse([i for i in by_words if score[i]>0],by_meaning);known=set(joined)
        return joined+[i for i in by_words if i not in known]
