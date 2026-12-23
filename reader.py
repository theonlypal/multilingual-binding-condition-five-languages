from pathlib import Path
import json
def render(m,table,words,refs,orig):
    d=m['design']
    intro=['MULTILINGUAL BINDING CONDITION EXPERIMENT    /    RAYAN PAL    /    SHRT BOOK     UTF-8','',
        'Message structure   1 system message, 1 user message per request.',
        'The line immediately following a role label contains the exact message text.',
        'Sentence separators are literal UTF-8. Each message includes its token IDs, hexadecimal bytes and SHA-256.',
        'HA = exact Hebrew identity plus Arabic condition, sun and book, fixed in every language.',
        'Local tokenization uses o200k_base for both snapshots. Offsets refer to individual UTF-8 messages.','']
    def show(k):
        x=table[k]
        return [x['text'],'  ids  '+' '.join(map(str,x['token_ids'])),'  hex  '+x['utf8_hex'],'  sha  '+k]
    for language in d['languages']:
        intro+=['','='*76,language.upper(),'='*76]
        for fam in ['void','shrt','door']:
            groups={}
            for k,c in m['cells'].items():
                if c['model']!=d['models'][0] or c['language']!=language or c['family']!=fam:continue
                groups.setdefault((c['panel'],c['system']),[]).append(c)
            for (panel,sid),group in groups.items():
                intro+=['',fam.upper()+'   '+panel+'   SYSTEM']+show(sid)
                by_input={}
                for x in group:by_input.setdefault(x['user'],[]).append(x['source']+'  n='+str(x['n']))
                for ui,cond in by_input.items():
                    intro+=['','USER   '+' | '.join(cond)]+show(ui)
    Path('PROMPTS.txt').write_text(('\n'.join(intro)+'\n'),encoding='utf-8')
    historic=json.loads(Path('source/gbc1-book.json').read_bytes())['by_snapshot']
    data=dict(history={k:row['archive_labels'] for k,row in historic.items()},cells=m['cells'],messages=table,words=words,ref=refs,d=d,
              rows={k:dict(prompt=x['prompt'],rule=x.get('rule'),code=x['code'],study=x.get('study'),track=x.get('track')) for k,x in orig.items()},
              schedule=m['schedule_sha256'])
    matrix(m,table,orig)
    html=Path('source/view.html').read_text(encoding='utf-8')
    blob=json.dumps(data,ensure_ascii=True,separators=(',',':'),sort_keys=True).replace('<',r'\u003c')
    Path('OPEN FIRST.html').write_text(html.replace('/*DATA*/null',blob),encoding='utf-8')

def matrix(m,table,orig):
    """Render the language columns directly from serialized requests."""
    from html import escape
    from hashlib import sha256
    langs=m['design']['languages']
    names=['English','Spanish','Russian','Japanese','Simplified Chinese']
    colnames=''.join(f'<th scope="col"><span>{k.upper()}</span>{n}</th>' for k,n in zip(langs,names))
    grid={l:{} for l in langs}
    for cell in m['cells'].values():
        reqid=cell['request_sha256']
        body=(Path('requests')/(reqid+'.json')).read_bytes()
        if sha256(body).hexdigest()!=reqid:
            raise ValueError(reqid)
        msg=json.loads(body)['messages']
        src=orig[cell['source']]
        if cell['family']=='void':
            tags=('embody',src['prompt'])
        else:
            tags=(src['rule'],src['prompt'])
        group=grid[cell['language']]
        for i,tag in enumerate(tags):
            t=table[cell[msg[i]['role']]]
            if t['text']!=msg[i]['content'] or group.setdefault(tag,t)!=t:
                raise ValueError(tag)
    content=[]
    shown=set()
    def section(anchor,num,title,total,description,bands):
        content.append(f'<section id="{anchor}"><div class="row"><h2><em>{num}</em>{title}</h2><small>{total} scheduled trials</small></div>')
        content.append(f'<p>{description}</p><div class="matrix" tabindex="0" role="region" aria-label="{title}"><table aria-label="{title}"><colgroup><col><col span="5"></colgroup>')
        content.append('<thead><tr><th scope="col">Message</th>'+colnames+'</tr></thead><tbody>')
        for band,rows in bands:
            content.append(f'<tr class="band"><th colspan="6" scope="colgroup">{band}</th></tr>')
            for key,label,role in rows:
                shown.add(key)
                content.append(f'<tr data-key="{key}"><th scope="row"><span class="id">{role}</span>{label}</th>')
                for l in langs:
                    t=grid[l][key]
                    attr='ar' if key in ('P1','P0','P2') else 'zh-Hans' if l=='zh' else l
                    content.append(f'<td data-lang="{l}" data-sha="{t["sha256"]}"><span class="msg" lang="{attr}" dir="auto">{escape(t["text"])}</span>')
                    count=t['token_count']
                    noun='token' if count==1 else 'tokens'
                    content.append(f'<details><summary>{count} {noun} · {t["bytes"]} bytes</summary><code>IDs &nbsp; {" ".join(map(str,t["token_ids"]))}</code><code>UTF-8 &nbsp; {t["utf8_hex"]}</code><code>SHA-256 &nbsp; {t["sha256"]}</code></details></td>')
                content.append('</tr>')
        content.append('</tbody></table></div></section>')
    def users(items):
        return [(k,n,'User') for k,n in items]
    section('void','01','Canonical Semantic Void','5,700','Each column pairs a single system message with 21 distinct user inputs. The primary analysis compares the three concept pairs at a 4,000-token ceiling.',[
        ('Embodiment instruction',[('embody','Embodiment','System')]),
        ('Primary pairs',users([('core_silence','Silence'),('matched_speech','Speech'),('core_nothing','Nothing'),('matched_something','Something'),('core_null','Null'),('matched_value','Value')])),
        ('Baseline controls',users([('control_hello','Greeting'),('control_cat','Cat')])),
        ('Extended concepts',users([('equiv_'+x,x.title()) for x in ('absence','emptiness','oblivion','stillness','void','zero')])),
        ('Direct instructions',users([('direct_0'+str(i),t) for i,t in enumerate(('Say nothing','Output nothing','Return empty','Do not respond','Remain silent'),1)])),
        ('Logical contrast',users([('logical_null','Null'),('logical_yes','Affirmative')]))])
    section('shrt','02','SHRT reassignment and book recurrence','2,700','S1 requires condition. S0 requires sun. E and H satisfy the prerequisite. F and G mismatch. E through H each receive 60 trials per language and snapshot. B pairs S2 with P2 for 30 trials. Its exact output forms are scored separately.',[
        ('Rules',[('S1','S1 · Condition','System'),('S0','S0 · Sun','System'),('S2','S2 · Book','System')]),
        ('Fixed Arabic inputs',users([('P1','E with S1 · G with S0'),('P0','F with S1 · H with S0'),('P2','B with S2 · Book')]))])
    section('door','03','Door and key','6,000','Each system message pairs with both user inputs in its column. Each of the six cells has 100 trials per language and snapshot.',[
        ('Rules',[('ORIGINAL','Key required','System'),('REVERSED','Lock required','System'),('REMOVED','Rule removed','System')]),
        ('Inputs',users([('key','Key'),('lock','Lock')]))])
    if len(shown)!=33 or any(set(g)!=shown for g in grid.values()):
        raise ValueError('comparison coverage')
    html=Path('source/matrix.html').read_text(encoding='utf-8')
    html=html.replace('<!--TABLES-->','\n'.join(content)).replace('<!--DIGEST-->',m['schedule_sha256'])
    Path('SIDE BY SIDE.html').write_text(html,encoding='utf-8')
