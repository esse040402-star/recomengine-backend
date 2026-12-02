const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright'),assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});try{
for(const track of ['gamer','nongamer']){
const p=await b.newPage();p.setDefaultTimeout(9000);const errs=[];p.on('pageerror',e=>errs.push(e.message));
let writes=[],completed=0;p.on('request',req=>{if(req.url().endsWith('/answers')&&req.method()==='PUT')writes.push(req.postDataJSON().answers);});p.on('response',r=>{if(r.url().endsWith('/complete')&&r.status()===200)completed++;});
await p.route('https://**',r=>r.abort());
await p.goto('http://127.0.0.1:8010');const click=(a)=>p.locator(a).first().click(),ans=id=>click('[data-action="answer"][data-id="'+id+'"]'),next=()=>click('[data-action="next"]'),on=id=>p.locator('[data-action="answer"][data-id="'+id+'"]').getAttribute('aria-checked');
await click('[data-action="guest-start"]');await click('[data-action="track"][data-value="'+track+'"]');
for(let i=1;i<=7;i++){await ans(0);if(i===4){await ans(1);assert.equal(await on(0),'true');await ans(3);assert.equal(await on(0),'false');await ans(0);await ans(1);assert.equal(await on(3),'false');}if(i===7)await ans(2);await next();}
await p.waitForURL('**/#/result');for(let w=0;w<120&&completed<1;w++)await p.waitForTimeout(100);assert.equal(completed,1);await p.goto('http://127.0.0.1:8010/#/profile');
await click('[data-action="profile-tab"][data-value="play-profile"]');await click('[data-action="start"][data-kind="preference"]');
for(let i=1;i<=30;i++){if(i===1)assert.equal(await on(0),'true');else if(i===5){assert.equal(await on(0),'true');assert.equal(await on(2),'true');}else{await ans(0);if([3,7,8,9,10,11,12,13,15,19,20,21,23,25,26,28,30].includes(i)){await ans(1);assert.equal(await on(0),'true');assert.equal(await on(1),'true');}if(i===9){await ans(2);assert.equal(await on(2),'false');}}await next();}
await p.waitForURL('**/#/report');for(let w=0;w<120&&completed<2;w++)await p.waitForTimeout(100);await p.reload();await p.waitForSelector('[data-screen="report"]');assert(writes.some(rows=>rows.some(r=>r.question_id==='V3_PROFILE_09'&&r.answer.join()==='0,1')));assert(writes.some(rows=>rows.some(r=>r.question_id.endsWith('_ONB_04')&&r.answer.join()==='0,1')));assert.equal(completed,2);assert.deepEqual(errs,[]);console.log(track+': 7 + 30, exclusive answers, prefill, API save, reload OK');await p.close();
}
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1});
