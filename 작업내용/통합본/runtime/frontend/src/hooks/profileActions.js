import { toggleFeedback, setFeedbackChoice, feedbackChoice, isPlayed } from '../services/feedbackService';
export function profileActions(c) {
    const form = id => c.forms.current[id], valid = id => form(id)?.reportValidity(), data = id => new FormData(form(id)); return {
        'mode': ({ value }) => c.patch({ mode: value }), 'dismiss-banner': () => c.patch({ bannerDismissed: true }),
        'save': ({ id }) => { c.dispatch({ type: 'save-game', id }); c.toast(c.state.saved.includes(id) ? '찜한 게임에서 뺐어요.' : '찜한 게임에 담았어요.'); },
        'game-feedback': ({ id }) => c.showDialog('feedbackDialog', { id }, { choice: feedbackChoice(c.state.feedback?.[id]) }),
        'feedback-draft-choice': ({ value }) => c.setUI({ dialogDraft: { ...c.dialogDraft, choice: c.dialogDraft?.choice === value ? null : value } }),
        'feedback-save': ({ id }) => {
            const choice = c.dialogDraft?.choice ?? null;
            const next = setFeedbackChoice(c.state.feedback?.[id], choice);
            const feedback = { ...c.state.feedback };
            if (!next.played && !next.hidden && !next.sentiment) delete feedback[id];
            else feedback[id] = next;
            c.patch({ feedback }); c.closeDialog();
            c.toast(choice ? '게임 피드백을 저장했어요.' : '피드백 선택을 해제했어요.');
        },
        'played-mark': ({ id }) => {
            const previous = c.state.feedback?.[id] || {};
            const next = toggleFeedback(previous, 'played');
            const feedback = { ...c.state.feedback };
            if (!next.played && !next.hidden && !next.sentiment) delete feedback[id];
            else feedback[id] = next;
            c.patch({ feedback });
            c.toast(isPlayed(previous) ? '플레이 기록을 해제했어요.' : '이미 플레이한 게임이므로 앞으로 추천에서 제외할게요.');
        },
        'filters': () => c.showDialog('filtersDialog'),
        'apply-filters': () => { const f = data('filter-form'); c.patch({ filters: { platforms: f.getAll('platforms'), avoid: f.getAll('avoid') } }); c.closeDialog(); },
        'reset-filters': () => { c.patch({ filters: {} }); c.closeDialog(); },
        'customize': () => c.showDialog('customizeBody', {}, c.state.home),
        'home-style': ({ value }) => c.setUI({ dialogDraft: { ...c.dialogDraft, style: value } }),
        'home-game': ({ id }) => c.setUI({ dialogDraft: { ...c.dialogDraft, game: id } }),
        'save-home': () => { c.patch({ home: c.dialogDraft }); c.closeDialog(); c.toast('홈 색상을 적용했어요.'); },
        'apply-theme': ({ id }) => { c.patch({ home: { style: 'fixed', game: id } }); c.goto('home'); c.toast('이 게임의 색상을 홈에 적용했어요.'); },
        'edit-profile': () => c.showDialog('profileEditorBody', {}, c.state.profile),
        'avatar': ({ value }) => c.setUI({ dialogDraft: { ...c.dialogDraft, avatar: value } }),
        'profile-color': ({ value }) => c.setUI({ dialogDraft: { ...c.dialogDraft, color: value } }),
        'profile-banner': ({ id }) => c.setUI({ dialogDraft: { ...c.dialogDraft, banner: id } }),
        'save-profile': () => { if (!valid('profile-form')) return; const f = data('profile-form'), name = String(f.get('name')).trim(); if (!name) return; c.patch({ profile: { ...c.dialogDraft, name, bio: String(f.get('bio')).trim() } }); c.closeDialog(); c.toast('프로필을 저장했어요.'); },
        'write-review': ({ id }) => { c.setUI({ reviewGame: id }); c.showDialog('reviewForm', { id }); },
        'save-review': () => { if (!valid('review-form')) return; const f = data('review-form'), text = String(f.get('text')).trim(); if (!text || text.length > 10) return c.toast('플레이 경험을 1~10자로 입력해주세요.'); const id = f.get('game'); c.patch({ reviews: [{ id: crypto.randomUUID(), game: id, rating: Number(f.get('rating')), createdAt: new Date().toISOString(), text, name: c.state.profile.name }, ...c.state.reviews] }); c.goto('game/' + id + '/reviews'); c.toast('내 평가를 저장했어요.'); },
        'restart-onboarding': () => c.showDialog('restartDialog'),
        'account-login': () => c.showDialog('accountDialog', { signup: false }),
        'account-signup': () => c.showDialog('accountDialog', { signup: true }),

        'account-submit': async () => {
            if (!valid('account-form')) return;

            const formData = Object.fromEntries(data('account-form'));
            const isSignup = c.dialog.params.signup;

            if (isSignup && formData.password !== formData.passwordConfirm) {
                c.toast('비밀번호가 일치하지 않습니다.');
                return;
            }

            try {
                // 인증 후에도 닉네임과 이메일을 다시 채울 수 있도록 저장
                // 비밀번호는 보안상 저장하지 않음
                if (isSignup) {
                    localStorage.setItem(
                        'recomengine-signup-prefill',
                        JSON.stringify({
                            name: formData.name,
                            email: formData.email
                        })
                    );
                }

                const result = await c.authenticate(isSignup, formData);

                if (result === 'email-confirmation') {
                    c.toast('인증 메일을 보냈어요. 이메일을 확인해 주세요.');
                    return;
                }

                if (result?.ok || result === true) {
                    const next = result.quickCompleted ? 'home' : result.quickDraft ? 'survey/quick' : 'track-select';
                    c.setUI({ forceOnboarding: false });
                    c.goto(next);
                    c.toast(result.guestSessionClaimFailed
                        ? '로그인은 완료됐지만 이전 비회원 진단 연결에 실패했어요. 다시 로그인해 연결을 재시도할 수 있어요.'
                        : result.quickCompleted ? '로그인되었습니다.' : '로그인되었습니다. 먼저 빠른 취향 찾기를 진행해 주세요.');
                }
            } catch (e) {
                c.toast(e.message);
            }
        },

        'account-recover-local': () => { c.recoverLocal(); c.toast('이 기기의 미전송 변경을 복구했어요.'); },
        'account-retry-save': async () => { try { await c.retrySave(); } catch (e) { c.toast(e.message) } },
        'account-logout': async () => { try { if (await c.logout()) { c.setUI({ forceOnboarding: true, guidedChat: null, chatTurns: [], chatBusy: false }); c.goto('welcome'); } } catch (e) { c.toast(e.message) } }
    };
}
