// Builds the real data AND a throwaway fixture of every verification state, then drives a real browser.
const {chromium}=require('playwright');const {execFileSync,spawn}=require('child_process');const fs=require('fs'),os=require('os'),path=require('path');
const ROOT=path.resolve(__dirname,'..'),PY=process.env.PYTHON||'python3',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'oos-'));
const iso=n=>new Date(Date.now()-n*864e5).toISOString().slice(0,10),ts=n=>iso(n)+'T01:00:00+00:00';
const base=(id,x)=>({id,title:'TEST FIXTURE '+id,category:'Competitions',organiser:'Test organiser',source_name:'Test source',source_url:'https://example.invalid/s/'+id,official_url:'https://example.invalid/o/'+id,description:'Test fixture. Not a real opportunity.',eligibility:['Test rule'],mode:'Online',cost:'free',deadline:iso(-100),verification:'verified',last_verified:iso(1),needs_review:false,check:{},...x});
const fx=[base('fresh',{check:{result:'ok',last_attempt:ts(0),last_success:ts(0)}}),base('stale',{last_verified:iso(30),check:{result:'ok',last_attempt:ts(0),last_success:ts(0),last_unchanged_at:ts(0)}}),
base('unreach',{last_verified:iso(2),check:{result:'unreachable',last_attempt:ts(0),last_success:ts(5),error:'FetchError: timed out',failures:2}}),base('review',{needs_review:true}),
base('proposal',{needs_review:true,proposed:[{field:'deadline',current:iso(-100),proposed:'2099-06-06',source:'https://example.invalid/x',status:'pending_review'}]}),
base('closed',{deadline:new Date(new Date().setDate(new Date().getDate()-3)).toLocaleDateString('en-CA')}),
base('unver',{verification:'unverified'}),
base('never',{}),
base('upcoming',{opens:iso(-5),deadline:iso(-30)}),
base('open-now',{opens:iso(0),deadline:iso(-30)}),
base('closing',{deadline:iso(-3)})
];
fs.writeFileSync(path.join(tmp,'fx.json'),JSON.stringify(fx));
const sh=(a)=>execFileSync(PY,a,{cwd:ROOT,stdio:'pipe'}).toString();
sh(['build.py','--out',path.join(tmp,'real')]);const AP=path.join(tmp,'approved.json');sh(['tests/make_approved.py',AP]);sh(['build.py','--data',AP,'--out',path.join(tmp,'ap')]);sh(['build.py','--data',path.join(tmp,'fx.json'),'--out',path.join(tmp,'fx')]);
const procs=[[8771,'real'],[8772,'fx'],[8773,'ap']].map(([p,d])=>spawn(PY,['-m','http.server',p,'--directory',path.join(tmp,d)],{stdio:'ignore'}));
const R=[];const ok=(n,c,x='')=>R.push((c?'PASS ':'FAIL ')+n+(x!==''?' | '+x:''));
(async()=>{await new Promise(r=>setTimeout(r,1200));const b=await chromium.launch();const p=await(await b.newContext({viewport:{width:390,height:800}})).newPage();
const errs=[];p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error'&&!m.text().includes('ERR_NAME'))errs.push(m.text())});
const F='http://localhost:8772/index.html',U='http://localhost:8771/index.html';const go=async(u,h)=>{await p.goto(u+h);await p.waitForTimeout(250)};
// ---- fixture: UI must mirror backend state
await go(F,'#/discover');const badge=async id=>(await p.locator(`article:has-text("TEST FIXTURE ${id}") .row.sp span`).nth(1).textContent()).trim();
for(const [id,exp] of [['fresh','Verified'],['stale','Stale'],['unreach','Source unreachable'],['review','Needs review'],['proposal','Needs review'],['closed','Closed'],['unver','Unverified'],['never','Verified']])ok(`badge ${id}`,(await badge(id)).startsWith(exp),await badge(id));
const det=async id=>{await go(F,'#/o/'+id);return p.textContent('#app')};
let t=await det('unreach');ok('unreachable: attempt today + older success + error shown',t.includes('Last automatic attempt: '+iso(0))&&t.includes('source unreachable')&&t.includes('Last successful automatic check: '+iso(5))&&t.includes('timed out')&&t.includes('Source unreachable'));
t=await det('stale');ok('stale: still stale despite fresh unchanged auto-check',t.includes('Status: Stale')&&t.includes('Last confirmed: '+iso(30))&&t.includes('does not renew the confirmation date'));
t=await det('proposal');ok('proposal: suggestion shown, deadline unchanged',t.includes('source suggests a different deadline: 2099-06-06')&&t.includes(`(${iso(-100)}) stays until a person reviews`));
t=await det('never');ok('never-checked says never run',t.includes('Last automatic attempt: never run')&&t.includes('Last successful automatic check: never'));
t=await det('fresh');ok('fresh: attempt+success dates',t.includes('Last successful automatic check: '+iso(0))&&t.includes('Last confirmed: '+iso(1)));
await go(F,'#/discover');

for(const [status,expected] of [
['Upcoming',1],
['Open',8],
['Closing soon',1],
['Closed',1]
]){
 await p.selectOption('#st',status);
 const count=await p.locator('#list article').count();
 ok(`${status} status filter`,count===expected,`expected=${expected}, actual=${count}`);
}
// ---- compatibility: a listing created by discovery -> human approval must work in every existing feature
const A='http://localhost:8773/index.html';await go(A,'#/discover');ok('approved listing joins the 4 real ones',await p.locator('#list article').count()===5);
await p.fill('#q','approved from candidate');ok('search finds approved listing',await p.locator('#list article').count()===1);
ok('approved-by-default is shown Unverified',(await p.locator('#list article .row.sp span').nth(1).textContent()).trim().startsWith('Unverified'));
await p.locator('#list article h3 a').click();await p.waitForTimeout(250);t=await p.textContent('#app');ok('detail: organiser, source and aggregator notice',t.includes('Organiser: Test Org')&&t.includes('Source:')&&t.includes('only lists this'));
await p.click('button[data-a=save] >> nth=0');await p.click('button:text("Create my action plan") >> nth=0');await p.waitForTimeout(400);await p.locator('input[data-a=task]').first().check();ok('plan from generic template works',(await p.textContent('#plan')).includes('1 of 5 tasks'));
await p.click('button[data-a=track]');await p.selectOption('select[data-a=status]','Preparing');await p.reload();await p.waitForTimeout(250);ok('tracker persists',(await p.inputValue('select[data-a=status]'))==='Preparing');
await go(A,'#/dashboard');ok('dashboard shows approved listing',(await p.textContent('#app')).includes('TEST FIXTURE approved from candidate'));
// ---- real data
await go(U,'#/discover');ok('4 real cards',await p.locator('#list article').count()===4);ok('no fixture/demo text in real build',!(await p.content()).includes('TEST FIXTURE')&&!(await p.content()).includes('Demo listing'));
await go(F,'#/o/closed');t=await p.textContent('#app');ok('closed: no plan button',(await p.locator('button[data-a=plan]').count())===0&&t.includes('This listing has closed'));await go(U,'#/o/nsp-csss-2026');t=await p.textContent('#app');
ok('real data: confirmed date, honest never-run',/Last confirmed: \d{4}-\d\d-\d\d/.test(t)&&t.includes('Last automatic attempt: never run'));
const a=await p.locator('a[target=_blank]').evaluateAll(x=>x.map(e=>e.href+'|'+e.rel));ok('external links https+noopener',a.length>=2&&a.every(x=>x.startsWith('https://')&&x.includes('noopener')));
await p.locator('summary').click();await p.fill('#rtnsp-csss-2026','x');await p.click('button[data-a=report]');ok('report stored locally',await p.evaluate(()=>JSON.parse(localStorage.getItem('oos-v2')).reports.length)===1);
await go(U,'#/o/github-student-pack');await p.click('button:text("Create my action plan") >> nth=0');await p.waitForTimeout(400);t=await p.textContent('#plan');ok('rolling plan has no dates',t.includes('No deadline'));
await go(U,'#/o/gsoc-2027');await p.click('button:text("Create my action plan") >> nth=0');await p.waitForTimeout(400);ok('dated plan 2027',(await p.textContent('#plan')).includes('2027'));
await p.click('button[data-a=track]');await p.selectOption('select[data-a=status]','Applied');await p.reload();await p.waitForTimeout(250);ok('persists after reload',(await p.inputValue('select[data-a=status]'))==='Applied');
await go(U,'#/dashboard');ok('dashboard',(await p.textContent('#app')).includes('Google Summer'));
await p.evaluate(()=>localStorage.setItem('oos-v2',JSON.stringify({saved:['ghost'],plans:{},apps:{ghost:{status:'Applied',notes:''}},log:[],reports:[]})));await go(U,'#/dashboard');ok('stale ids safe',!(await p.textContent('#app')).includes('went wrong'));
await p.click('button[data-a=reset]');await p.click('button[data-a=reset]');ok('reset',(await p.textContent('#app')).includes('Nothing here yet'));
for(const [w,h] of [[360,740],[768,1024],[1280,800]])for(const [u,r] of [[U,''],[U,'discover'],[U,'o/gsoc-2027'],[F,'o/unreach']]){await p.setViewportSize({width:w,height:h});await go(u,'#/'+r);ok(`no overflow ${w} /${r}`,await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth)<=0)}
ok('no page/console errors',errs.length===0,errs.join('; '));
console.log(R.join('\n'));console.log(`${R.filter(x=>x.startsWith('PASS')).length} passed, ${R.filter(x=>x.startsWith('FAIL')).length} failed`);await b.close();procs.forEach(x=>x.kill());process.exit(R.some(x=>x.startsWith('FAIL'))?1:0)})().catch(e=>{console.log(R.join('\n'));console.log('SCRIPT ERROR',e.message.slice(0,300));procs.forEach(x=>x.kill());process.exit(1)});