const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright'), assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});try{
const p=await b.newPage();p.setDefaultTimeout(40000);const errors=[];p.on('pageerror',e=>errors.push(e.message));await p.route('**/*',r=>r.request().resourceType()==='image'&&r.request().url().startsWith('https://')?r.abort():r.continue());
const base='http://127.0.0.1:8010/';await p.goto(base);await p.locator('[data-action="guest-start"]').click();await p.locator('[data-action="track"][data-value="gamer"]').click();
for(let i=0;i<7;i++){await p.locator('[data-action="answer"]').first().click();await p.locator('[data-action="next"]').click();}
await p.waitForURL('**/#/result');await p.goto(base+'#/explore');
const gen=p.getByLabel('장르',{exact:true}),price=p.getByLabel('가격',{exact:true}),rate=p.getByLabel('유저 평가',{exact:true});await gen.waitFor();
const gs=await gen.locator('option').allTextContents();assert(gs.every(x=>/[가-힣]/.test(x)));assert.equal(new Set(gs).size,gs.length);assert.deepEqual(await price.locator('option').allTextContents(),['전체 가격','무료','할인 중']);assert.deepEqual(await rate.locator('option').allTextContents(),['모든 평가','긍정','부정']);
await rate.selectOption('negative');let neg=await p.locator('.explore-result-head strong').innerText();assert(Number(neg)>0);await rate.selectOption('positive');let pos=await p.locator('.explore-result-head strong').innerText();assert(Number(pos)>Number(neg));
await price.selectOption('free');await gen.selectOption('액션');console.log('positive/negative=',pos,neg,'free+positive+action=',await p.locator('.explore-result-head strong').innerText());assert(await p.locator('.explore-grid .game-card').count()>0);
await gen.selectOption('all');await rate.selectOption('all');await price.selectOption('sale');await p.waitForFunction(()=>document.querySelector('.explore-grid .game-card')!==null,{},{timeout:45000});console.log('sale loaded');
const rd='steam-1174180';await p.goto(base+'#/game/'+rd+'/reviews');
await p.locator('.steam-review-browser').waitFor();await p.getByText('Steam 조회 결과',{exact:false}).first().waitFor();await p.locator('.steam-review-card blockquote').first().waitFor();console.log('live',await p.locator('.review-scope').innerText(),await p.locator('.steam-review-summary p').first().innerText());
await p.getByLabel('평가',{exact:true}).selectOption('negative');await p.waitForFunction(()=>!document.querySelector('.review-live-status .spinner') && document.querySelector('.steam-review-card .negative'));assert.equal(await p.locator('.steam-review-card .positive').count(),0);console.log('live negative filter',await p.locator('.steam-review-card .negative').count());
assert.deepEqual(errors,[]);console.log('PASS');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
