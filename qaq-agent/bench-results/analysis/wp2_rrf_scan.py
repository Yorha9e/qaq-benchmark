# -*- coding: utf-8 -*-
"""WP2 RRF 扫描：五路全深度 → 加权 RRF → PoolCap → 折叠 → bench 资格(raw sim) → credit/fuse → 终6。
输出每组参数的池内 GT 进池率 + 终6命中率；cap40 vs cap120 对照。"""
import sqlite3, json, re, math, urllib.request, sys
from collections import defaultdict
import numpy as np

STOP = set("the a an of to and or is are was were for on in with that this".split())
TIME_KW = ['现行','最新','生效','历史','旧版','当前','current','latest','version','deprecated']
def is_ascii_letter(c): return ('a' <= c <= 'z') or ('A' <= c <= 'Z')
def is_digit(c): return '0' <= c <= '9'

def tokenize(text):
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if is_ascii_letter(c):
            j = i + 1
            while j < n and (is_ascii_letter(text[j]) or is_digit(text[j]) or text[j] in '_.-'): j += 1
            t = text[i:j].lower()
            if len(t) >= 2 and t not in STOP: out.append(t)
            i = j
        elif is_digit(c):
            j = i
            while j < n and is_digit(text[j]): j += 1
            while j < n and text[j] == '.' and j+1 < n and is_digit(text[j+1]):
                j += 2
                while j < n and is_digit(text[j]): j += 1
            t = text[i:j]
            if len(t) >= 2: out.append(t)
            i = j
        elif ord(c) >= 128:
            j = i; run = []
            while j < n and ord(text[j]) >= 128: run.append(text[j]); j += 1
            han = ''.join(run)
            if len(han) == 1: out.append(han)
            else:
                for k in range(len(han)-1): out.append(han[k:k+2])
            i = j
        else: i += 1
    return out

ENT_RE = [re.compile(r'[a-z]+[A-Z][A-Za-z0-9]*'), re.compile(r'[a-z0-9]+(?:_[a-z0-9]+)+'),
          re.compile(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+'), re.compile(r'\d+\.\d+(?:\.\d+)*'),
          re.compile(r'[A-Z]{2,}'), re.compile(r'[A-Za-z0-9]*\d[A-Za-z0-9_.\-]*')]
def entities(text):
    s = set()
    for r in ENT_RE:
        for m in r.findall(text):
            if m.lower(): s.add(m.lower())
    return s

def title_text(path, section):
    base = re.split(r'[/\\]', path)[-1]
    if '.' in base[1:]: base = base.rsplit('.', 1)[0]
    return base + ' ' + (section or '')

def extract_date(q):
    m = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', q)
    if m: return f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
    m = re.search(r'(\d{4})年(\d{1,2})月', q)
    if m: return f'{int(m.group(1)):04d}-{int(m.group(2)):02d}'
    return None
def extract_ver(q):
    m = re.search(r'v?(\d+\.\d+(?:\.\d+)*)', q)
    return m.group(1) if m else None
def has_time_kw(q):
    lq = q.lower()
    return any(k in lq for k in TIME_KW)
def date_tier(dd, qk):
    if not dd or not qk: return -1
    if dd == qk: return 0
    if len(dd) >= 7 and len(qk) >= 7 and dd[:7] == qk[:7]:
        return 0 if len(qk) == 7 else 1
    return -1

con = sqlite3.connect('file:bench.db?mode=ro', uri=True)
cur = con.cursor()
chunk_rows = cur.execute('SELECT chunk_id, text, entry_ids FROM chunks').fetchall()
ent_rows = cur.execute('SELECT id, path, section, block_idx, scope, project_id, status, source_type, version, created_seq FROM entries').fetchall()
ent_map = {r[0]: dict(path=r[1], section=r[2] or '', block=r[3], scope=r[4], project=r[5], status=r[6], source=r[7], version=r[8], created=r[9]) for r in ent_rows}
event_ts = {r[0]: r[1] for r in cur.execute('SELECT seq, wall_ts FROM events')}
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb: parent[ra] = rb
for eid in ent_map: find(eid)
for f, t in cur.execute("SELECT from_id, to_id FROM relations WHERE relation='alias'"): union(f, t)
canon = {e: find(e) for e in ent_map}
# 每个家族的正典代表（优先非 alias 自身；简单取 id 最小）
fam_members = defaultdict(list)
for e, f in canon.items(): fam_members[f].append(e)
fam_canonical = {f: min(es) for f, es in fam_members.items()}
path_fam = defaultdict(set)
for e, d in ent_map.items(): path_fam[d['path']].add(canon[e])
conflict_ids = set()
for f, t in cur.execute("SELECT from_id, to_id FROM relations WHERE relation='conflict'"):
    conflict_ids.add(f); conflict_ids.add(t)

chunk_ids, texts, paths, sections, scopes, projects, statuses, sources, aliases, versions, dates, ents = [], [], [], [], [], [], [], [], [], [], [], []
for cid, text, eids in chunk_rows:
    eid = json.loads(eids)[0]; d = ent_map[eid]
    ts = event_ts.get(d['created'])
    import datetime
    date = datetime.datetime.fromtimestamp(ts/1000, datetime.timezone.utc).strftime('%Y-%m-%d') if ts else ''
    chunk_ids.append(cid); texts.append(text); paths.append(d['path']); sections.append(d['section'])
    scopes.append(d['scope']); projects.append(d['project']); statuses.append(d['status']); sources.append(d['source'])
    aliases.append(canon[eid] != eid); versions.append(d['version']); dates.append(date); ents.append(entities(text))
N = len(chunk_ids); cid2idx = {c:i for i,c in enumerate(chunk_ids)}
path2idxs = defaultdict(list)
for i,p in enumerate(paths): path2idxs[p].append(i)

postings, ent_post, title_post, lengths = {}, {}, {}, []
for i, text in enumerate(texts):
    toks = tokenize(text); tf = {}
    for t in toks: tf[t] = tf.get(t,0)+1
    lengths.append(len(toks))
    for t,f in tf.items(): postings.setdefault(t, []).append((i,f))
    for e in ents[i]: ent_post.setdefault(e, []).append(i)
    for t in set(tokenize(title_text(paths[i], sections[i]))): title_post.setdefault(t, []).append(i)
avgdl = sum(lengths)/N
df = {t:len(v) for t,v in postings.items()}

def bm25_full(qtoks):
    sc = {}
    for t in set(qtoks):
        posts = postings.get(t)
        if not posts: continue
        d = df[t]; idf = math.log((N-d+0.5)/(d+0.5)+1)
        for i,f in posts:
            sc[i] = sc.get(i,0.0) + idf*(f*2.2)/(f + 1.2*(1-0.75+0.75*lengths[i]/avgdl))
    return sc

def count_rank(inv, qset):
    cnt = {}
    for t in qset:
        for i in inv.get(t, []): cnt[i] = cnt.get(i,0)+1
    return sorted(cnt.items(), key=lambda kv:(-kv[1], chunk_ids[kv[0]]))

def time_channel(q):
    dk, vk, kw = extract_date(q), extract_ver(q), has_time_kw(q)
    if not dk and not vk and not kw: return [], set()
    cands = []
    for i in range(N):
        active = statuses[i] in ('active','pending')
        tier = -1
        if dk: tier = date_tier(dates[i], dk)
        if tier < 0 and vk and vk in ents[i]: tier = 2
        if tier < 0 and kw and active: tier = 3
        if tier >= 0: cands.append((i, tier, active, dates[i]))
    cands.sort(key=lambda x:(x[1], not x[2], -int(x[3].replace('-','') or 0) if x[3] else 0, chunk_ids[x[0]]))
    cands = cands[:20]
    qual = {i for i,t,a,d in cands if t < 3}
    return [i for i,t,a,d in cands], qual

vec_rows = cur.execute('SELECT chunk_id, embedding, dim FROM vectors').fetchall()
dim = vec_rows[0][2]
V = np.zeros((N,dim), dtype=np.float32)
for cid, blob, d in vec_rows:
    i = cid2idx.get(cid)
    if i is not None:
        a = np.frombuffer(blob, dtype=np.float32)
        if a.size == dim: V[i] = a
Vn = V / np.clip(np.linalg.norm(V,axis=1,keepdims=True),1e-9,None)

def dense_full(q):
    req = urllib.request.Request('http://localhost:11434/v1/embeddings', data=json.dumps({'model':'bge-m3','input':q}).encode(), headers={'Content-Type':'application/json'})
    emb = np.array(json.load(urllib.request.urlopen(req,timeout=30))['data'][0]['embedding'],dtype=np.float32)
    qv = emb/np.clip(np.linalg.norm(emb),1e-9,None)
    sims = Vn @ qv
    return np.argsort(-sims,kind='stable'), sims

AUTH = {'formal':1.0,'project_doc':0.9,'meeting':0.7,'chat':0.5}
def scope_fit(scope, qproject):
    if scope == 'global': return 0.7
    if scope == 'project:'+qproject: return 1.0
    return 0.4
def credit(i, qproject):
    auth = AUTH.get(sources[i],0.5) * (0.9 if aliases[i] else 1.0)
    fresh = 1.0 if statuses[i]=='active' else (0.6 if statuses[i]=='pending' else 0.25)
    anch = 1.0
    conf = 1.0 if chunk_ids[i] and ent_map.get(json.loads(chunk_rows[i][2])[0],{}).get('path') and False else 0.0
    # conflict by entry id
    eid = json.loads(chunk_rows[i][2])[0]
    conf = 1.0 if eid in conflict_ids else 0.0
    return max(0.0,min(1.0,0.30*fresh+0.30*auth+0.25*scope_fit(scopes[i],qproject)+0.15*anch-0.30*conf))

def simulate(channels, sims, qproject, gt_idxs, gt_path_idxs, rrf_k, weights, pool_cap, use_server_qualified=False, bm25_rank=None, time_qual=None, matched_by=None):
    # channels: dict name->ordered idx list (already truncated per_channel_k=20; dense top100)
    rrf = {}
    for name, ch in channels.items():
        w = weights.get(name,1.0)
        if w <= 0: continue
        for r,i in enumerate(ch,1): rrf[i] = rrf.get(i,0.0) + w/(rrf_k+r)
    order = sorted(rrf.items(), key=lambda kv:(-kv[1], chunk_ids[kv[0]]))
    # canonical-first on equal RRF within same family
    order.sort(key=lambda kv:(-kv[1], 0 if canon.get(json.loads(chunk_rows[kv[0]][2])[0]) == json.loads(chunk_rows[kv[0]][2])[0] else 1, chunk_ids[kv[0]]))
    pool = [i for i,s in order[:pool_cap]]
    # fold: first per family
    seen=set(); alive=[]
    for i in pool:
        eid=json.loads(chunk_rows[i][2])[0]; f=canon[eid]
        if f in seen: continue
        seen.add(f); alive.append(i)
    pool_in = bool(set(alive)&gt_idxs)
    pool_in_path = bool(set(alive)&gt_path_idxs)
    # bench qualification
    qual=[]
    for i in alive:
        if use_server_qualified:
            ok = sims[i] >= 0.55 or (bm25_rank and bm25_rank.get(i,0)>=1 and bm25_rank.get(i,0)<=5) or any(ch in ('entity','title') for ch in (matched_by or {}).get(i,[])) or (time_qual and i in time_qual)
        else:
            ok = sims[i] >= 0.55
        if ok: qual.append(i)
    if not qual: return pool_in, False, len(alive), 0, pool_in_path, False
    qsims=[sims[i] for i in qual]; mn,mx=min(qsims),max(qsims)
    scored=[]
    for i in qual:
        ns = 0.5 if mx-mn<1e-12 else (sims[i]-mn)/(mx-mn)
        cr = credit(i,qproject)
        scored.append((0.6*ns+0.4*cr,i))
    scored.sort(key=lambda x:(-x[0],chunk_ids[x[1]]))
    final6=[i for s,i in scored[:6]]
    return pool_in, bool(set(final6)&gt_idxs), len(alive), len(qual), pool_in_path, bool(set(final6)&gt_path_idxs)

qs = {q['id']:q for q in [json.loads(l) for l in open('bench-questions/bench-questions-v0.jsonl',encoding='utf-8')]}
probe = json.load(open('bench-results/analysis/absent_rank_probe.json',encoding='utf-8'))
rowsets={}
for cfg in ['enhanced-modeA','enhanced-modeB']:
    rowsets[cfg]=[r['qid'] for r in probe['configs'][cfg]['detail'] if r['bucket']=='not_in_response']

# 预计算每行五路（dense top100, 其余 top20）
data={}
for qid in sorted(set(rowsets['enhanced-modeA'])|set(rowsets['enhanced-modeB'])):
    q=qs[qid]; qtoks=tokenize(q['question']); qents=entities(q['question'])
    d_order,sims=dense_full(q['question'])
    bm25_sc=bm25_full(qtoks); bm_order=[i for i,s in sorted(bm25_sc.items(),key=lambda kv:(-kv[1],chunk_ids[kv[0]]))]
    ent_order=[i for i,c in count_rank(ent_post,qents)]
    title_order=[i for i,c in count_rank(title_post,set(qtoks))]
    time_order,time_qual=time_channel(q['question'])
    # GT family
    gt_paths={x.split('#')[0] for x in (q.get('expect_refs') or [])}
    gf=set()
    for gp in gt_paths: gf |= path_fam.get(gp,set())
    fam_paths={p for p,fs in path_fam.items() if fs&gf}
    gt_idxs=set(i for p in fam_paths for i in path2idxs.get(p,[]))
    gt_path_idxs=set(i for p in gt_paths for i in path2idxs.get(p,[]))
    data[qid]=dict(q=q,sims=sims,gt_idxs=gt_idxs,gt_path_idxs=gt_path_idxs,
        channels={'dense':[int(x) for x in d_order[:100]],'bm25':bm_order[:20],'entity':ent_order[:20],'title':title_order[:20],'time':time_order},
        bm25_rank={i:r+1 for r,i in enumerate(bm_order[:20])},time_qual=time_qual,
        matched_by={i:[n for n,ch in [('dense',[int(x) for x in d_order[:100]]),('bm25',bm_order[:20]),('entity',ent_order[:20]),('title',title_order[:20]),('time',time_order)] if i in set(ch)] for i in set(bm_order[:20]+ent_order[:20]+title_order[:20]+time_order)})
    print('precomputed',qid,file=sys.stderr)

settings=[]
for k in [10,20,40,60,100]: settings.append((f'k={k}',k,{'dense':1,'bm25':1,'entity':1,'title':1,'time':1}))
settings += [
 ('w:dense+bm25×2',60,{'dense':2,'bm25':2,'entity':1,'title':1,'time':1}),
 ('w:lexical×2',60,{'dense':1,'bm25':2,'entity':2,'title':2,'time':1}),
 ('w:no-time',60,{'dense':1,'bm25':1,'entity':1,'title':1,'time':0}),
]
results=[]
for label,k,w in settings:
    for cap in [40,120]:
        for mode in ['bench_rawsim','server_qualified']:
            row={'setting':label,'rrf_k':k,'weights':w,'pool_cap':cap,'qualification':mode,'configs':{}}
            for cfg in ['enhanced-modeA','enhanced-modeB']:
                qids=rowsets[cfg]; pool_hit=final_hit=pool_hit_path=final_hit_path=0
                for qid in qids:
                    d=data[qid]; q=d['q']
                    # Mode B per-domain visibility: filter each channel to domain or global
                    ch=d['channels']
                    if cfg=='enhanced-modeB':
                        doms=q.get('project_domain')
                        if isinstance(doms,str): doms=[doms]
                        doms=set(doms or [])
                        def vis(i):
                            eid=json.loads(chunk_rows[i][2])[0]; dd=ent_map[eid]
                            return not doms or dd['project'] in doms or dd['scope']=='global'
                        ch={n:[i for i in xs if vis(i)] for n,xs in ch.items()}
                    qp=(q.get('project_domain') if isinstance(q.get('project_domain'),str) else (q.get('project_domain') or [None])[0]) or ''
                    pi,fi,alive,nq,pip,fip=simulate(ch,d['sims'],qp,d['gt_idxs'],d['gt_path_idxs'],k,w,cap,use_server_qualified=(mode=='server_qualified'),bm25_rank=d['bm25_rank'],time_qual=d['time_qual'],matched_by=d['matched_by'])
                    pool_hit+=pi; final_hit+=fi; pool_hit_path+=pip; final_hit_path+=fip
                row['configs'][cfg]={'n':len(qids),'pool_hit':pool_hit,'pool_rate':round(pool_hit/len(qids),3),'final6_hit':final_hit,'final6_rate':round(final_hit/len(qids),3),'pool_hit_path':pool_hit_path,'pool_rate_path':round(pool_hit_path/len(qids),3),'final6_hit_path':final_hit_path,'final6_rate_path':round(final_hit_path/len(qids),3)}
            results.append(row)

json.dump({'generated_at':'2026-11-30','rowsets':rowsets,'results':results},open('/tmp/wp2_results.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(json.dumps(results,ensure_ascii=False,indent=1))
