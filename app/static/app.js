const $=s=>document.querySelector(s);
const codeInput=$('#code');
const languageSelect=$('#language');
const lineNumbers=$('#lineNumbers');
const highlightedCode=$('#highlightedCode');
const syntaxLayer=$('.syntax-layer');
const editorKeywords={
  Python:'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield self',
  JavaScript:'async await break case catch class const continue debugger default delete do else export extends finally for from function if import in instanceof let new return super switch this throw try typeof var void while with yield true false null undefined',
  TypeScript:'abstract any as async await boolean break case catch class const continue debugger default delete do else enum export extends finally for from function if implements import in instanceof interface let namespace new private protected public readonly return super switch this throw try type typeof var void while true false null undefined',
  Java:'abstract boolean break byte case catch char class const continue default do double else enum extends final finally float for if implements import instanceof int interface long new package private protected public return short static super switch this throw throws try void while true false null',
  'C':'auto break case char const continue default do double else enum extern float for goto if int long register return short signed sizeof static struct switch typedef union unsigned void volatile while',
  'C++':'alignas auto bool break case catch char class const constexpr continue default delete do double else enum explicit extern false float for friend if inline int long namespace new nullptr private protected public return short signed sizeof static struct switch template this throw try typedef typename union unsigned using virtual void volatile while',
  Go:'break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var',
  Rust:'as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while',
  SQL:'add all alter and as asc between by case cast column create cross current_date current_timestamp database default delete desc distinct drop else end exists fetch from full group having in index inner insert into is join left like limit not null offset on or order outer primary references right select set table then union unique update values when where with',
  CSS:'important media supports keyframes from to',
  Ruby:'BEGIN END alias and begin break case class def defined do else elsif end ensure false for if in module next nil not or redo rescue retry return self super then true undef unless until when while yield',
  PHP:'abstract and array as break callable case catch class clone const continue declare default do else elseif empty enddeclare endfor endforeach endif endswitch endwhile eval exit extends final finally for foreach function global if implements include include_once instanceof interface namespace new or print private protected public require require_once return static switch throw trait try use var while xor yield',
  HTML:'',
  R:'break else for function if in next repeat return switch TRUE FALSE NULL NA Inf NaN',
  Perl:'my our local sub use package if else elsif unless while until for foreach return undef die eval',
  Pascal:'and array begin case const div do downto else end file for function if implementation in interface mod not of or procedure program record repeat then to type until uses var while'
};
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function currentLanguage(){return languageSelect.value||guessLanguage(codeInput.value)}
function guessLanguage(src){if(/\b(def|import|from|elif|None|True|False)\b/.test(src))return 'Python';if(/\b(const|let|function|console\.)\b/.test(src))return 'JavaScript';if(/<\/?[a-z][\s\S]*>/i.test(src))return 'HTML';if(/\b(select|insert|update|create table)\b/i.test(src))return 'SQL';return 'Text'}
function highlight(src){
  const lang=currentLanguage();
  if(lang==='HTML')return esc(src).replace(/(&lt;\/?[A-Za-z][^&]*?&gt;)/g,'<span class="tok-tag">$1</span>');
  const keywords=new Set((editorKeywords[lang]||'').split(/\s+/).filter(Boolean));
  const commentStart=['Python','R','Ruby','Perl'].includes(lang)?'#':'//';
  const tokenPattern=/\/\*[\s\S]*?\*\/|\/\/[^\n]*|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$]*\b/g;
  let out='',last=0,m;
  while((m=tokenPattern.exec(src))!==null){out+=esc(src.slice(last,m.index));const t=m[0];let cls='';
    if(t.startsWith('/*')||t.startsWith('//')||(t.startsWith('#')&&['Python','R','Ruby','Perl'].includes(lang)))cls='tok-comment';
    else if(t[0]==='"'||t[0]==="'"||t[0]==='`')cls='tok-string';
    else if(/^\d/.test(t))cls='tok-number';
    else if(keywords.has(t))cls='tok-keyword';
    else if(/^[A-Za-z_$][\w$]*$/.test(t)&&/^\s*\(/.test(src.slice(m.index+t.length)))cls='tok-function';
    out+=cls?`<span class="${cls}">${esc(t)}</span>`:esc(t);last=tokenPattern.lastIndex;
  }
  out+=esc(src.slice(last));
  return out||' ';
}
function refreshEditor(){
  const value=codeInput.value;
  highlightedCode.innerHTML=highlight(value)+'\n';
  const count=Math.max(1,value.split('\n').length);
  lineNumbers.textContent=Array.from({length:count},(_,i)=>i+1).join('\n');
  syncEditorScroll();
}
function syncEditorScroll(){syntaxLayer.scrollTop=codeInput.scrollTop;syntaxLayer.scrollLeft=codeInput.scrollLeft;lineNumbers.style.transform=`translateY(${-codeInput.scrollTop}px)`}
codeInput.addEventListener('input',refreshEditor);
codeInput.addEventListener('scroll',syncEditorScroll);
languageSelect.addEventListener('change',refreshEditor);
refreshEditor();

document.querySelectorAll('.tab').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('active',x===b));$('#pastePanel').classList.toggle('hidden',b.dataset.tab!=='paste');$('#uploadPanel').classList.toggle('hidden',b.dataset.tab!=='upload')});
$('#analyzeBtn').onclick=async()=>{const btn=$('#analyzeBtn');if(!codeInput||!languageSelect){alert('The code editor or language selector is missing. Refresh the page.');return;}btn.disabled=true;btn.textContent='Analyzing…';try{const r=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:codeInput.value,language:languageSelect.value||'',use_ai:true})});const data=await r.json();if(!r.ok)throw Error(data.detail||'Analysis failed');render([data]);}catch(e){alert(e.message||'Analysis failed. Check the server terminal for details.')}finally{btn.disabled=false;btn.innerHTML='Analyze code <b>→</b>'}};
$('#chooseFiles').onclick=()=>$('#files').click();
function showSelectedFiles(files){const names=[...files].map(f=>f.name);$('#uploadBtn').disabled=!names.length;$('#uploadSelection').innerHTML=names.length?`<b>${names.length} file(s) selected:</b><ul>${names.map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:'No files selected.';$('#uploadStatus').textContent=''}
$('#files').onchange=()=>showSelectedFiles($('#files').files);
$('#dropzone').ondragover=e=>{e.preventDefault();$('#dropzone').style.borderColor='var(--blue)'};
$('#dropzone').ondragleave=()=>$('#dropzone').style.borderColor='';
$('#dropzone').ondrop=e=>{e.preventDefault();$('#dropzone').style.borderColor='';if(e.dataTransfer.files.length){$('#files').files=e.dataTransfer.files;showSelectedFiles($('#files').files)}};
$('#uploadBtn').onclick=async()=>{const btn=$('#uploadBtn'),files=[...$('#files').files];if(!files.length)return;btn.disabled=true;btn.textContent='Analyzing…';$('#uploadStatus').textContent='Uploading '+files.length+' file(s)…';try{const fd=new FormData();files.forEach(f=>fd.append('files',f));const r=await fetch('/api/analyze-files',{method:'POST',body:fd});const d=await r.json();if(!r.ok)throw Error(d.detail||'Upload failed');$('#uploadStatus').textContent=`Upload successful: ${d.file_count} source file(s) analyzed. Files: ${(d.uploaded_filenames||[]).join(', ')}`;render(d.results)}catch(e){$('#uploadStatus').textContent='Upload failed: '+e.message;alert(e.message)}finally{btn.disabled=!$('#files').files.length;btn.textContent='Analyze uploaded files →'}};
function validationNote(v,label){if(!v)return '';const cls=v.status==='checks_passed'?'validated':'validation-warning';return `<div class="validation ${cls}"><b>${label}: ${esc(v.status)}</b> · ${esc(v.validator||'No dedicated validator')}<br>${esc(v.message)}</div>`}
function candidateFindings(items){if(!items?.length)return '';return `<div class="candidate-findings"><h4>Findings in the proposed correction — suggestion not approved</h4>${items.map(x=>`<div class="candidate-item"><b>${esc(x.severity)} · ${esc(x.code)} · line ${esc(x.line)}</b> <span class="tag">${x.classification==='remaining_original'?'Still present from original code':'Introduced by proposed correction'}</span><p>${esc(x.message)}</p><p>${esc(x.suggestion||x.explanation||'Review this finding and update the proposed code.')}</p></div>`).join('')}</div>`}
function render(results){$('#results').classList.remove('hidden');const issues=results.reduce((n,r)=>n+r.total_issues,0),errors=results.reduce((n,r)=>n+r.errors,0),warnings=results.reduce((n,r)=>n+r.warnings,0);$('#summary').innerHTML=`<div class="metric"><b>${results.length}</b><span>Files reviewed</span></div><div class="metric"><b>${issues}</b><span>Original findings</span></div><div class="metric"><b style="color:var(--red)">${errors}</b><span>Errors / high</span></div><div class="metric"><b style="color:var(--amber)">${warnings}</b><span>Warnings</span></div>`;
$('#fileResults').innerHTML=results.map(r=>`<article class="filecard"><div class="filetitle"><b>${esc(r.filename)}</b><span>${esc(r.language)} · ${r.total_issues} original finding(s) · ${r.metadata?.functions?.length||0} function(s)</span></div><div class="ai-status">AI review: ${esc(r.ai_status||'unknown')}${r.ai_model?' · '+esc(r.ai_model):''}</div>${r.issues.length?r.issues.map(x=>`<div class="issue"><div class="issuehead"><span class="severity ${esc(x.severity)}">${esc(x.severity)}</span><h4>${esc(x.message)}</h4><span class="hint">${esc(x.code)} · line ${x.line} · ${esc(x.category)}</span></div><p><b>Why it matters:</b> ${esc(x.explanation)}</p>${x.root_cause?`<p><b>Root cause:</b> ${esc(x.root_cause)}</p>`:''}<p><b>Suggested improvement:</b> ${esc(x.suggestion)}</p></div>`).join(''):'<div class="empty">✓ No issues were detected in the original code by the enabled checks. This does not guarantee the code is bug-free.</div>'}${r.corrected_code?`${validationNote(r.corrected_code_validation,'Correction checks passed')}<details class="corrected" open><summary>Validated file-level correction</summary><pre>${esc(r.corrected_code)}</pre><button class="secondary apply-suggestion" data-language="${esc(r.language)}">Apply suggestion to editor</button></details>`:r.corrected_code_validation?`${validationNote(r.corrected_code_validation,'Correction validation')}${candidateFindings(r.corrected_code_findings)}`:''}${r.optimized_code?`${validationNote(r.optimized_code_validation,'Optimization file-level checks passed')}<details class="corrected"><summary>Validated optimized code</summary><pre>${esc(r.optimized_code)}</pre><p>${esc(r.optimization_notes||'')}</p></details>`:''}<div class="notice"><b>Original-code findings:</b> ${esc(r.summary)} ${esc(r.ai_summary||'')} ${esc(r.disclaimer||'')}</div></article>`).join('');$('#results').scrollIntoView({behavior:'smooth',block:'start'})}
document.addEventListener('click',e=>{const b=e.target.closest('.apply-suggestion');if(!b)return;const pre=b.closest('.filecard')?.querySelector('.corrected pre');if(!pre)return;codeInput.value=pre.textContent;languageSelect.value=b.dataset.language||'';refreshEditor();document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('active',x.dataset.tab==='paste'));$('#pastePanel').classList.remove('hidden');$('#uploadPanel').classList.add('hidden');codeInput.focus();codeInput.scrollTop=0;syncEditorScroll();$('#code').scrollIntoView({behavior:'smooth',block:'center'})});
