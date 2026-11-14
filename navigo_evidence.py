"""Evidence presentation only: no diagnosis, new department rules or ranking changes."""
import html
import json
import math


def symptom_label(symptom_id, catalog, zh=False):
    item = next((x for x in catalog if x.get('symptom_id') == symptom_id), {})
    return item.get('symptom_zh' if zh else 'symptom_en') or symptom_id


def match_evidence(facility, result, catalog, zh=False):
    """Use returned match evidence, never infer a symptom from a department."""
    selected = list(dict.fromkeys(result.get('selected_symptom_ids', [])))
    supplied = facility.get('matched_symptom_ids')
    matched = [sid for sid in selected if sid in (supplied or [])]
    departments = [d.get('name_zh' if zh else 'name_en') or d.get('label') or d.get('department_code')
                   for d in result.get('matched_departments', [])
                   if d.get('department_code') in facility.get('matched_department_codes', [])]
    missing = [sid for sid in selected if sid not in matched] if supplied is not None else []
    return {
        'evidence_available': supplied is not None,
        'matched': [symptom_label(s, catalog, zh) for s in matched],
        'not_matched': [symptom_label(s, catalog, zh) for s in missing],
        'matched_count': len(matched), 'selected_count': len(selected),
        'departments': list(dict.fromkeys(d for d in departments if d)),
    }


def listed_specialties(facility, zh=False):
    """Return all directory-listed departments and those matching this query.

    This is not medical verification of currently offered services. It uses the
    backend's existing all_listed_specialties field, never inferring specialties
    from Google Maps names or free-text business descriptions.
    """
    raw = facility.get('all_listed_specialties')
    if not isinstance(raw, list):
        raw = []
    matched_codes = {str(c) for c in (facility.get('matched_department_codes') or [])}
    listed, matched, other, seen = [], [], [], set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        code = str(entry.get('department_code') or '').strip()
        label = str(entry.get('name_zh' if zh else 'name_en') or entry.get('name_zh')
                    or entry.get('name_en') or code).strip()
        if not code or not label or code in seen:
            continue
        seen.add(code)
        listed.append(label)
        if code in matched_codes:
            matched.append(label)
        else:
            other.append(label)
    return {'listed': listed, 'matched': matched, 'other': other, 'count': len(listed)}


def ranking_description(result, zh=False):
    method = result.get('ranking_method')
    if method == 'straight_line_distance_ascending_then_symptom_coverage':
        return ('依直線距離排序；距離相同時，以相符症狀數排序。無可用座標的院所列於後方。' if zh else
                'Sorted by straight-line distance, then symptom coverage for ties. Facilities without usable coordinates appear later.')
    if method == 'symptom_coverage_descending_then_name':
        return ('依相符症狀數排序，再依名稱排序；未使用距離排序。' if zh else
                'Sorted by symptom coverage, then name. Distance ranking is off.')
    return 'API 未提供排序方法。' if zh else 'The API did not provide its ranking method.'


def readable_distance(value):
    # JSON booleans are not distance measurements, despite float(True) == 1.0.
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (ValueError, TypeError):
        return None


def entrance_verified(facility):
    value = facility.get('physical_entrance_verified')
    return value is True or (isinstance(value, str) and value.strip().upper() == 'YES')


def offline_card(english, chinese):
    """Standalone UTF-8 card. Nothing leaves the device when this file is opened."""
    full_text = english + '\n\n' + chinese
    encoded = json.dumps(full_text, ensure_ascii=False).replace('<', '\\u003c')
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Navigo bilingual communication card</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4fafb;color:#12314f;font:20px/1.7 system-ui,sans-serif}
main{max-width:960px;margin:auto;padding:22px}h1{font-size:1.6rem;line-height:1.3}h2{font-size:1.25rem}
nav{display:flex;flex-wrap:wrap;gap:10px;margin:20px 0}button{font:inherit;font-size:16px;min-height:48px;
padding:8px 15px;background:white;color:#12314f;border:1px solid #aacbd0;border-radius:12px;cursor:pointer}
button[aria-pressed=true]{background:#d8f5f2;border-color:#008e96}button:focus-visible{outline:3px solid #008e96}
section{background:white;border:1px solid #d0e5e8;border-radius:18px;margin:18px 0;padding:20px}
pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}small{font-size:15px;display:block}
[hidden]{display:none!important}@media print{body{background:white}nav,#copy-status{display:none}section{break-inside:avoid}}
</style></head><body><main><h1>Navigo · Communication card<br><span lang="zh-Hant">雙語就醫溝通小卡</span></h1>
<small>Self-reported information for communication; not a diagnosis.<br>
<span lang="zh-Hant">自行陳述資訊，僅供溝通使用，不代表診斷。</span></small>
<nav aria-label="Card display controls">
<button data-mode="both" aria-pressed="true">Both / 雙語</button>
<button data-mode="en" aria-pressed="false">English</button>
<button data-mode="zh" aria-pressed="false">繁體中文</button>
<button id="copy">Copy / 複製</button><button id="print">Print / 列印</button></nav>
<p id="copy-status" role="status" aria-live="polite"></p>
<section id="en" lang="en"><h2>English</h2><pre>''' + html.escape(english) + '''</pre></section>
<section id="zh" lang="zh-Hant"><h2>繁體中文</h2><pre>''' + html.escape(chinese) + '''</pre></section>
<small>Review the text before sharing. Translation templates await independent bilingual review.<br>
<span lang="zh-Hant">分享前請確認內容；翻譯範本尚待獨立雙語審查。</span></small>
</main><script>
document.querySelectorAll('[data-mode]').forEach(button=>button.addEventListener('click',()=>{
 const mode=button.dataset.mode;document.getElementById('en').hidden=mode==='zh';
 document.getElementById('zh').hidden=mode==='en';
 document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
}));
document.getElementById('print').addEventListener('click',()=>window.print());
document.getElementById('copy').addEventListener('click',async()=>{
 try{await navigator.clipboard.writeText(''' + encoded + ''');
 document.getElementById('copy-status').textContent='Copied / 已複製';}
 catch(_){document.getElementById('copy-status').textContent='Select the card text and copy it manually. / 請選取小卡文字後手動複製。';}
});
</script></body></html>'''
