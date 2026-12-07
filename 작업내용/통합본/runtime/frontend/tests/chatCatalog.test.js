import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveChatCatalogGame} from '../src/utils/chatCatalog.js';
const games=[
  {id:'bf5',app:1238810,title:'Battlefield™ V'},
  {id:'metro',app:412020,title:'Metro Exodus'},
  {id:'witcher',app:292030,title:'The Witcher 3: Wild Hunt — Remastered'}
];
test('chat uses entire browser catalog as fallback for unverified names',()=>{
  assert.equal(resolveChatCatalogGame({title:'Battlefield 5'},games)?.id,'bf5');
  assert.equal(resolveChatCatalogGame({title:'Metro Exodus'},games)?.id,'metro');
  assert.equal(resolveChatCatalogGame({title:'The Witcher 3: Wild Hunt'},games)?.id,'witcher');
  assert.equal(resolveChatCatalogGame({title:'Battlefield 4'},games),null);
});
test('verified app id is never replaced by a conflicting title',()=>{
  assert.equal(resolveChatCatalogGame({steam_app_id:412020,title:'Battlefield 5'},games)?.id,'metro');
  assert.equal(resolveChatCatalogGame({steam_app_id:999,title:'Battlefield 5'},games),null);
});

test('non-Latin catalog names are retained',()=>{
  const games=[{id:'jp',app:1954420,title:'麻雀一番街'},{id:'cn',app:1242700,title:'墲人之境-无人之境'}];
  assert.equal(resolveChatCatalogGame({title:'麻雀一番街'},games)?.id,'jp');
  assert.equal(resolveChatCatalogGame({title:'墲人之境-无人之境'},games)?.id,'cn');
});
