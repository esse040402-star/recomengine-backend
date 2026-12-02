// Run with the local START.cmd server. Uses the real Steam listing and archive.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright'),assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});try{
 const p=await b.newPage();p.setDefaultTimeout(55000);const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.route('https://**',r=>r.abort());await p.goto('http://127.0.0.1:8010');
 await p.locator('[data-action="guest-start"]').click();await p.locator('[data-action="track"][data-value="gamer"]').click();
 for(let i=0;i<7;i++){await p.locator('[data-action="answer"]').first().click();await p.locator('[data-action="next"]').click();}
 await p.waitForURL('**/#/result');await p.goto('http://127.0.0.1:8010/#/news');
 for(const kind of ['sale','new','updates']){
   const s=p.locator('[data-section="'+kind+'"]');
   await s.locator('.news-count').filter({hasText:'조회'}).waitFor();
   const read=()=>s.locator('.news-card h3').allTextContents(),first=await read();assert(first.length);
   await s.getByRole('button',{name:'2페이지',exact:true}).click();await s.locator('.news-count').filter({hasText:/2페이지.*조회/}).waitFor();
   const second=await read();assert(second.length);assert.notDeepEqual(first,second);
   await s.getByRole('button',{name:'이전',exact:true}).click();assert.deepEqual(await read(),first);
   console.log(kind+': pages 1 → 2 → 1 OK');
 }
 await p.getByRole('tab',{name:'할인 게임'}).click();const d=p.locator('[data-section="sale"]');
 await d.locator('.news-count').filter({hasText:'조회'}).waitFor();const last=await d.getByRole('button',{name:/^\d+페이지$/}).last().getAttribute('aria-label');
 await d.getByRole('button',{name:last,exact:true}).click();await d.locator('.news-count').filter({hasText:new RegExp(last+'.*조회')}).waitFor();assert(await d.getByRole('button',{name:'다음',exact:true}).isDisabled());
 assert.deepEqual(errors,[]);console.log('last page '+last+' OK');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
