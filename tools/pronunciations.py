"""Makes due_crew/outloud/said/words.txt.gz and two.txt from two open dictionaries.

    python3 tools/pronunciations.py <misaki 0.7.4, unpacked> <wiki-pronunciation-dict 1.0.1, unpacked>

The first is on PyPI (its wheel), the second on npm. `ours.txt` beside them is written by hand and wins over both."""
import glob
import gzip
import io
import json
import os
import re
import sys
from collections import Counter

if len(sys.argv) != 3:
    sys.exit(__doc__)
D = os.path.join(sys.argv[1], "misaki", "data", "")
WIKI = glob.glob(os.path.join(sys.argv[2], "**", "en-raw.json"), recursive=True)[0]
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "due_crew", "outloud", "said", "")
VOC=set("AIOWYbdfhijklmnpstuvwzæðŋɑɔəɛɜɡɪɹʃʊʌʒʤʧˈˌθT")
V="AIOWYiuæɑɔəɛɜɪʊʌ"
def k(p): return p.replace('ɾ','T').replace('ᵻ','ɪ').replace('ᵊ','ə').replace('ɐ','ə')
def mis(n): return {w:k(p) for w,p in json.load(open(D+n)).items() if isinstance(p,str)}, {w for w,p in json.load(open(D+n)).items() if not isinstance(p,str)}
gold,het=mis('us_gold.json');silver,_=mis('us_silver.json')
SUB=[("d͡ʒ","ʤ"),("t͡ʃ","ʧ"),("dʒ","ʤ"),("tʃ","ʧ"),("eɪ","A"),("oʊ","O"),("əʊ","O"),("aɪ","I"),("ʌɪ","I"),("aʊ","W"),("ɔɪ","Y"),("ɜː","ɜɹ"),("ɜɹɹ","ɜɹ"),("ɝ","ɜɹ"),("ɚ","əɹ"),("ɛə","ɛɹ"),("ɹɹ","ɹ"),
 ("ɒ","ɑ"),("ɐ","ə"),("ᵻ","ɪ"),("ɾ","T"),("r","ɹ"),("g","ɡ"),("ː",""),("ʔ","t"),("ɫ","l"),("l̩","əl"),("n̩","ən"),("m̩","əm"),("ɨ","ɪ"),("a","æ")]
def wik(w,raws):
    best=None
    for r in raws:
        if r[0]!='/' : continue
        t=r.strip('/')
        t=re.sub(r"\((.*?)\)",r"\1",t)
        t=t.replace('ˈ','\x01').replace("'",'\x01').replace('ˌ','\x02').replace('.','').replace(' ','').replace('‿','')
        t=re.sub('[\x01\x02]',lambda m:m[0],t)
        # diphthongs may be split only by syllable dots, already gone
        for a,b in SUB:t=t.replace(a,b)
        t=re.sub('([\x01\x02])([^%s\x01\x02]*)'%V,lambda m:m[2]+m[1],t).replace('\x01','ˈ').replace('\x02','ˌ')
        if any(c not in VOC for c in t): continue
        n=sum(c in V for c in t)
        if 'ˈ' not in t:
            if n>1: continue
            t=re.sub('([%s])'%V,r'ˈ\1',t,count=1)
        if t.count('ˈ')!=1: continue
        # heard in British without its r's
        if len(re.findall(r'r(?=[^aeiouyr]|$)',w.replace('rh','r').replace('rr','r')))>t.count('ɹ'): continue
        us=('oʊ' in r)*2+('ɹ' in r or 'r' in r)-('əʊ' in r)*3-('ɒ' in r)*3-('ː' in r)-('ʌɪ' in r)*2
        if best is None or us>best[0]: best=(us,t)
    return best and best[1]
wiki={}
for w,r in json.load(open(WIKI)).items():
    if w.isalpha() and w.islower() and w.isascii() and len(w)>3:
        p=wik(w,r)
        if p: wiki[w]=p
kk=lambda p:p.replace('ɾ','T')
G=json.load(open(D+'us_gold.json'));S=json.load(open(D+'us_silver.json'))
VOCAB=set("AIOQSTWYᵊabcdefhijklmnopqrstuvwxyzɑɐɒæβɔðʤəɚɛɜɡɪŋɹʃʧʊʌʒθˈˌᵻ")
ok=lambda w,p:w.isascii() and w.replace("'","").isalpha() and all(c in VOCAB for c in p)
keep={};src={};two={}
def put(w,p,s):
    if ok(w,p): keep[w]=p;src[w]=s
def derived(w):
    r=[]
    if w.endswith('s'): r+=[w[:-1],w[:-2] if w.endswith('es') else '',w[:-3]+'y' if w.endswith('ies') else '']
    if w.endswith('ed'): r+=[w[:-1],w[:-2],w[:-3],w[:-3]+'y' if w.endswith('ied') else '']
    if w.endswith('ing'): r+=[w[:-3],w[:-3]+'e',w[:-4]]
    return any(x and (x in G or x in S) for x in r)
for w,p in wiki.items():
    if not derived(w): put(w,p,'wiki')
for d,n in((S,'silver'),(G,'gold')):
    # names first, so an ordinary word of the same letters wins
    for w in sorted(d,key=lambda w:(w==w.lower(),w)):
        p=d[w]
        if len(w)<2 or (w.isupper()): continue
        if isinstance(p,str): put(w.lower(),kk(p),n)
        elif w==w.lower():
            q={k:kk(v) for k,v in p.items() if v}
            put(w,q['DEFAULT'],n)
            if len(set(q.values()))>1: two[w]=q
V2='AIOQWYaeiouɑɐɒæɔəɚɛɜɪʊʌᵊᵻ'
print(len(keep),Counter(src.values()),len(two))
H='''# How words are said. Made from two open dictionaries, changed to one alphabet: misaki 0.7.4 (hexgrad, Apache License 2.0), and
# Wiktionary by way of wiki-pronunciation-dict 1.0.1 (CC BY-SA 3.0) for what misaki hasn't got. This file is CC BY-SA 3.0.
'''
b=io.BytesIO()
with gzip.GzipFile(fileobj=b,mode='wb',mtime=0) as f:f.write((H+''.join(f'{w} {p}\n' for w,p in sorted(keep.items()))).encode())
open(OUT+'words.txt.gz','wb').write(b.getvalue());print(len(b.getvalue())//1000,'KB')
names={'DEFAULT':'','None':'END','VBD':'PAST','VBN':'PAST','VBP':None}
with open(OUT+'two.txt','w') as f:
    f.write("# Words said two ways, by what they do in the sentence: the usual way first. From misaki 0.7.4 (hexgrad, Apache License 2.0).\n")
    for w,q in sorted(two.items()):
        parts=[q['DEFAULT']]
        for tag,v in q.items():
            n=names.get(tag,tag)
            if n and v!=q['DEFAULT'] and f'{n}={v}' not in parts: parts.append(f'{n}={v}')
        f.write(' '.join([w]+parts)+'\n')
