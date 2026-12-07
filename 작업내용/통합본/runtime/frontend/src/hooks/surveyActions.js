import E from '../services/preferenceEngine';
import {scoreDynamicSurvey} from '../services/dynamicSurvey.js';
import { generateSurvey } from '../services/recommendationService';
import { saveDiagnosisToBackend } from '../services/recommendationService';
export function chooseOption(question, answers, id) { let selected = [...(answers[question.id] || [])]; const option = question.options.find(o => o.id === id); if (!option) return answers; if (question.max === 1) selected = [id]; else if (selected.includes(id)) selected = selected.filter(x => x !== id); else if (option.prefs?.none) selected = [id]; else { selected = selected.filter(x => !question.options.find(o => o.id === x)?.prefs?.none); if (selected.length >= question.max) return answers; selected.push(id); } return { ...answers, [question.id]: selected }; }
export function surveyActions(c) {
    const patch = c.patch;
    const start = (kind, reset = false, track = c.state.track) => { if (!track && kind!=='preference') { c.showDialog('profile-track'); return; } if (kind === 'deep' && !c.state.drafts.deep && !reset) { c.goto('deep-intro'); return; } track=track||'gamer'; const d = reset ? null : c.state.drafts[kind]; patch({ track, drafts: { ...c.state.drafts, [kind]: d || { runId: crypto.randomUUID(), origin: 'PAGE', answers: {}, index: 0, startedAt: new Date().toISOString(), ...(kind !== 'deep' ? { schema: 3 } : {}), ...(kind === 'preference' ? { track, answers:E.inheritedProfile(c.state.quick,track), questions: E.profileQuestions() } : {}) } } }); c.goto('survey/' + kind); };
    return {
        'track': ({ value }) => start('quick', true, value), 'profile-track': ({ value }) => { c.closeDialog(); start('preference', true, value); },
        'start': ({ kind }) => start(kind), 'resume': ({ kind }) => c.goto('survey/' + kind),
        'answer': ({ kind, id }) => { if(kind==='deep'&&c.aiBusyRef.current)return; const d = c.state.drafts[kind], q = c.questions(kind)[d.index]; patch({ drafts: { ...c.state.drafts, [kind]: { ...d, answers: chooseOption(q, d.answers, id) } } }); },
        'previous': ({ kind }) => { if(kind==='deep'&&c.aiBusyRef.current)return; const d = c.state.drafts[kind]; patch({ drafts: { ...c.state.drafts, [kind]: { ...d, index: Math.max(0, d.index - 1) } } }); c.setUI({ surveyDirection: -1 }); },
        'next': async ({ kind }) => {
            if(kind==='deep'&&c.aiBusyRef.current)return;
            const d = c.state.drafts[kind];
            const qs = c.questions(kind);

            if (!d.answers[qs[d.index].id]?.length) return;

            if (d.index < qs.length - 1) {
                patch({
                    drafts: {
                        ...c.state.drafts,
                        [kind]: { ...d, index: d.index + 1 },
                    },
                });
                c.setUI({ surveyDirection: 1 });
                window.scrollTo(0, 0);
                return;
            }

            if (!E.validAnswers(qs, d.answers)) {
                c.toast('답변하지 않은 질문을 확인해주세요.');
                return;
            }

            let analysis;
            if(kind==='deep'&&d.source==='ollama'){
                if(c.aiBusyRef.current)return;
                c.aiBusyRef.current=true;c.setUI({generationBusy:true});
                const epoch=++c.requestEpoch.current;
                try{analysis=await scoreDynamicSurvey(d,d.answers);if(epoch!==c.requestEpoch.current)return;}
                catch(error){if(epoch===c.requestEpoch.current)c.toast(error.message);return;}
                finally{c.aiBusyRef.current=false;c.setUI({generationBusy:false});}
            }
            const current=c.latestState.current;
            const drafts = { ...current.drafts };
            delete drafts[kind];

            const completedSurvey = {
                runId: d.runId || crypto.randomUUID(),
                origin: 'PAGE',
                startedAt: d.startedAt,
                completed: true,
                answers: structuredClone(d.answers),
                questions: qs,
                track: d.track || c.state.track,
                source: d.source,
                ...(analysis?{analysis,surveyId:d.surveyId}:{}),
                ...(kind !== 'deep' ? { schema: 3 } : {}),
                completedAt: new Date().toISOString(),
            };

            const nextState = {
                ...current,
                [kind]: completedSurvey,
                drafts,
                filters: kind==='deep' ? current.filters : {},
                bannerDismissed: false,
            };

            patch({
                [kind]: completedSurvey,
                drafts,
                filters: kind==='deep' ? current.filters : {},
                bannerDismissed: false,
            });

            c.setUI({ forceOnboarding: false });
            c.goto(kind === 'quick' ? 'result' : 'report');

            c.toast(
                kind === 'quick'
                    ? '첫 추천이 준비됐어요.'
                    : analysis && !analysis.weights.length ? '설문을 완료했어요. 추가 선호가 없어 기존 추천을 유지해요.' : '분석 결과를 추천과 내 취향 랭킹에 반영했어요.'
            );

            // Supabase 저장은 화면 이동을 막지 않고 백그라운드에서 진행
            if(analysis)return; // AI answers and validated results are saved through the account-state queue.
            saveDiagnosisToBackend(nextState)
                .then((result) => {
                    if (result) c.toast('진단 결과와 추천 게임을 서버에 저장했어요.');
                })
                .catch((error) => {
                    console.error('진단 결과 저장 실패:', error);
                    c.toast('추천은 표시되었지만 서버 저장에 실패했어요. 다시 확인이 필요합니다.');
                });
        },
        'pause': ({kind}={}) => { if(c.generationBusy)return; if(kind==='deep'){c.setUI({profileTab:'play-profile'});c.goto('profile');}else c.goto('home'); c.toast('답변을 저장했어요. 이어서 진행할 수 있습니다.'); },
        'retake': ({ kind }) => c.showDialog('retake', { kind }),
        'confirm-retake': ({ kind }) => { c.closeDialog(); if (kind === 'deep') { const drafts = { ...c.state.drafts }; delete drafts.deep; patch({ drafts }); c.goto('deep-intro'); } else start(kind, true); },
        'generate': async () => {
            if(!c.state.quick?.completed){c.goto('home');return;}
            if(c.aiBusyRef.current)return;
            c.aiBusyRef.current=true;c.setUI({generationBusy:true,generationError:null});
            const epoch=++c.requestEpoch.current;
            try{
                const generated=await generateSurvey(c.state);
                if(epoch!==c.requestEpoch.current)return;
                const current=c.latestState.current;
                patch({drafts:{...current.drafts,deep:{...generated,runId:crypto.randomUUID(),origin:'PAGE',startedAt:new Date().toISOString(),track:current.track,answers:{},index:0}}});
                c.goto('survey/deep');
            }catch(error){if(epoch===c.requestEpoch.current)c.setUI({generationError:error.message});}
            finally{c.aiBusyRef.current=false;c.setUI({generationBusy:false});}
        },
        'cancel-generation':()=>{c.requestEpoch.current++;c.setUI({generationError:null,profileTab:'play-profile'});c.goto('profile');},

        'confirm-restart': () => { patch({ track: null, quick: null, deep: null, preference: null, drafts: {}, filters: {}, bannerDismissed: false }); c.requestEpoch.current++; c.setUI({ guidedChat: null, chatModeRequired:false, forceOnboarding: true }); c.closeDialog(); c.goto('welcome'); c.toast('첫 7문항부터 다시 시작할 수 있어요.'); }
    };
}

