function mediaKey(url) {
  // Full/thumbnail variants of the same Steam screenshot or IGDB image are one picture.
  const s=String(url||''); const ss=s.match(/ss_([a-f0-9]{20,})/i); if(ss)return 'steam:'+ss[1].toLowerCase();
  const ig=s.match(/images\.igdb\.com\/igdb\/image\/upload\/[^/]+\/([^/?#]+)/i); if(ig)return 'igdb:'+ig[1];
  return s.split('?')[0];
}
function collectMedia(title, ...groups) {
  const items=[], seen=new Map();
  const safe=u=>typeof u==='string'&&(/^(https:\/\/|\/assets\/)/.test(u))&&u!=='/assets/image-fallback.svg';
  for(const row of groups.flat()) {
    if(!row||!safe(row.src))continue;
    const key=mediaKey(safe(row.source)?row.source:row.src);
    if(seen.has(key))continue;
    seen.set(key,true); items.push({...row,alt:row.alt||title+' 이미지 '+(items.length+1),thumb:safe(row.thumb)?row.thumb:row.src});
  }
  return items.length?items:[{src:'/assets/image-fallback.svg',thumb:'/assets/image-fallback.svg',alt:title+' 이미지 미제공'}];
}

export {collectMedia,mediaKey};
