import React from 'react';
import {createRoot} from 'react-dom/client';
import {HashRouter} from 'react-router-dom';
import {AppProvider} from './state/AppContext';
import App from './App';
import './styles/global.css';
import E from './services/preferenceEngine';
import {loadBrowserCatalog,dbMode,CATALOG} from './services/gameService';
loadBrowserCatalog().then(()=>{if(dbMode)E.setRecommendationCatalog(CATALOG);return createRoot(document.getElementById('root')).render(<React.StrictMode><HashRouter><AppProvider><App/></AppProvider></HashRouter></React.StrictMode>)}).catch(()=>{document.getElementById('root').textContent='게임 목록을 불러오지 못했습니다. 연결을 확인하고 새로고침해 주세요.'});
