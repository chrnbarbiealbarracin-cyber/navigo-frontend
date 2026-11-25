"""Targeted V19 interface changes for unmatched current health concerns."""


def apply_family_fallback(html):
    def replace(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise ValueError('Unexpected V19 fallback integration anchor: ' + old[:70])
        html = html.replace(old, new, 1)

    replace('id="browse-family-live" onclick="state.selectedDept=\'Family Medicine\';state.currentPage=1;document.getElementById(\'filter-dept\').value=\'Family Medicine\';setFacilityType(\'clinic\');switchTab(\'find\')" class="rounded-full',
            'id="browse-family-live" onclick="browseFamilyFallback()" class="hidden rounded-full')
    replace('customNotes: [],', 'customNotes: [],\n      familyFallbackNotes: new Set(),')
    replace('function renderSymptomGrids() {\n      const isZh = state.lang === \'zh\';',
            '''function renderSymptomGrids() {
      const isZh = state.lang === 'zh';
      const familyButton=document.getElementById('browse-family-live');
      familyButton.classList.toggle('hidden',!hasFamilyFallback());
      familyButton.textContent=isZh?'瀏覽家醫科診所':'Browse Family Medicine Clinics';''')
    replace('matchOk:!!result.ok};', 'matchOk:!!result.ok, familyFallback:result.ok===true && result.family_fallback===true && matched.length===0};')
    replace('document.getElementById(\'concern-translation\').value=r.translation;',
            '''document.getElementById('concern-translation').value=r.translation;
      if(r.familyFallback){
        document.getElementById('ai-confirm-text').textContent=zh?'沒有相符的預設症狀。建議科別：家庭醫學科。':'No reviewed symptom matched. Recommended department: Family Medicine (家醫科).';
        const explanation=document.createElement('p');
        explanation.className='w-full text-xs font-medium text-navy/80';
        explanation.textContent=zh?'若為非緊急不適，可先由家醫科醫師評估，必要時轉介專科。若有嚴重或突然的緊急症狀，例如胸痛或呼吸困難，請撥打119。':'For non-emergency concerns, a Family Medicine physician can assess you and refer you to a specialist if needed. For emergency symptoms such as severe chest pain or difficulty breathing, call 119.';
        const browse=document.createElement('button');
        browse.type='button';browse.className='btn-primary-teal px-3 py-2 rounded-xl text-xs font-extrabold w-full';
        browse.textContent=zh?'瀏覽家醫科診所':'Browse Family Medicine Clinics';
        browse.onclick=browseFamilyFallback;actions.append(explanation,browse);
      }else if(r.matchOk&&!matched.length){
        document.getElementById('ai-confirm-text').textContent=zh?'未辨識出目前的個人健康不適。請描述您的不適。':'No current personal health concern identified. Please describe your health concern.';
      }''')
    replace('if(keepOriginal){if(!state.customNotes.includes(r.raw))',
            '''if(r.familyFallback&&keepOriginal)state.familyFallbackNotes.add(r.raw);
      else if(r.matchOk&&r.ids.length)state.familyFallbackNotes.delete(r.raw);
      if(keepOriginal){if(!state.customNotes.includes(r.raw))''')
    replace("document.getElementById('symptom-search-input').value='';dismissAiConfirm();renderSymptomGrids();renderBilingualCard();",
            """if(addMatches&&!keepOriginal){
        document.getElementById('symptom-search-input').value='';
        dismissAiConfirm();
      }
      renderSymptomGrids();
      renderBilingualCard();""")
    replace('function dismissAiConfirm(){', '''function hasFamilyFallback(){return state.customNotes.some(note=>state.familyFallbackNotes.has(note));}
    function browseFamilyFallback(){
      if(reviewedConcern?.familyFallback)acceptConcern(false,true);
      if(!hasFamilyFallback())return;
      state.selectedDept='Family Medicine';state.currentPage=1;
      document.getElementById('filter-dept').value='Family Medicine';
      setFacilityType('clinic');switchTab('find');
    }
    function dismissAiConfirm(){''')
    replace('state.customNotes = [];\n      state.noteTranslations', '''state.customNotes = [];
      state.familyFallbackNotes.clear();
      state.selectedDept='all';
      document.getElementById('filter-dept').value='all';
      state.noteTranslations''')
    replace("state.selectedDept = 'recommended';\n      } else {\n        state.selectedDept = 'all';", "state.selectedDept = 'recommended';\n      } else if(hasFamilyFallback()){\n        state.selectedDept = 'Family Medicine';\n        setFacilityType('clinic');\n      } else {\n        state.selectedDept = 'all';")
    replace("banner.classList.toggle('hidden',!result.matched_departments?.length);\n      document.getElementById('recommended-banner-text').textContent=(result.matched_departments||[]).map(d=>zh?d.name_zh:d.name_en).join(' · ');", """const fallback=state.selectedDept==='Family Medicine'&&hasFamilyFallback();
      banner.classList.toggle('hidden',!fallback&&!result.matched_departments?.length);
      document.getElementById('recommended-banner-text').textContent=fallback?(zh?'家庭醫學科（無相符症狀時的建議）':'Family Medicine (fallback guidance)'):(result.matched_departments||[]).map(d=>zh?d.name_zh:d.name_en).join(' · ');""")
    return html
