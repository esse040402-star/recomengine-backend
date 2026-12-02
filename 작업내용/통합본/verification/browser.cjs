// 실행 중인 START.cmd를 대상으로 하는 독립 브라우저 회귀 검사. Steam 응답만 고정합니다.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),args:['--no-sandbox']});
 try{
  const p=await b.newPage({viewport:{width:1200,height:720}});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(15000);
  const base='http://127.0.0.1:8010/';
  await p.route('https://**',r=>r.abort());
  await p.route('**/api/steam/details?*',r=>r.fulfill({json:{details:{}}}));
  const news={updatedAt:'2026-11-26T00:00:00Z',data:{news:[],newReleases:[{app:1,title:'Excluded test',adultSexual:true},{app:2,title:'Visible test',adultSexual:false},{app:3,title:'Unknown test'}],sales:[{app:4,title:'Sale test',discount:50,originalPrice:200000,price:100000,discountEnd:1800000000,currency:'KRW'},{app:5,title:'Unknown end',discount:50,originalPrice:200000,price:100000,currency:'KRW'}]}};
  await p.route('**/api/market?*',r=>r.fulfill({json:news}));
  await p.route('**/api/news/pages?*',r=>{const k=new URL(r.request().url()).searchParams.get('kind'),items=news.data[k==='sale'?'sales':k==='new'?'newReleases':'news'];return r.fulfill({json:{items,total:items.length,checkedAt:news.updatedAt}});});
  await p.goto(base);await p.locator('[data-action="guest-start"]').click();await p.locator('[data-action="track"][data-value="gamer"]').click();
  for(let i=0;i<7;i++){await p.locator('[data-action="answer"]').first().click();await p.locator('[data-action="next"]').click();}
  await p.waitForURL('**/#/result');console.log('7-question survey passed');
  await p.goto(base+'#/game/elden');const tab=p.getByRole('tab',{name:'유저 평가'});
  await tab.scrollIntoViewIfNeeded();const before=await p.evaluate(()=>scrollY);await tab.click();await p.waitForURL('**/reviews');
  const after=await p.evaluate(()=>scrollY);assert(before>50 && Math.abs(before-after)<30);console.log('reviews scroll',before,after);
  await p.getByRole('tab',{name:'시스템 사양'}).click();assert(await p.evaluate(()=>scrollY)>50);
  await p.goto(base+'#/news');await p.getByText('Sale test',{exact:true}).waitFor();
  assert(await p.getByText(/할인 종료일:.*2027/).count());assert(await p.getByText('할인 종료일: Steam 미제공').count());
  assert.equal(await p.getByText('Excluded test').count(),0);await p.getByText('Unknown test').waitFor();
  await p.getByLabel(/분류 미확인/).check();assert.equal(await p.getByText('Unknown test').count(),0);await p.getByText('Visible test').waitFor();assert.deepEqual(errors,[]);
  console.log('sale expiry and new release filters passed');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
