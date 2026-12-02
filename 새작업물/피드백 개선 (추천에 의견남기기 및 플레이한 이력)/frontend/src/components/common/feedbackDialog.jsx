import React from 'react';
import '../../styles/feedback.css';

export function feedbackDialog(ctx, id) {
  const game = ctx.game(id);
  if (!game) return null;

  const saved = ctx.state.feedback?.[id] || {};
  const draft = ctx.dialogDraft || {};
  const legacy = { uninterested: 'not_fit', disliked: 'dislike', liked: 'like' };
  const selected = draft.choice ?? saved.choice ?? legacy[saved.sentiment] ??
    (saved.played || saved.hidden ? 'exclude' : null);
  const reason = draft.reason ?? saved.reason ??
    (saved.played ? 'already_played' : saved.hidden ? 'not_interested' : '');

  const options = [
    ['not_fit', '내 취향에 맞지 않아요', '이 게임과 비슷한 게임이 추천 목록에 덜 나타나도록 해요.', '비슷한 게임 추천 낮추기'],
    ['dislike', '재미없어요', '이 게임의 특징을 살펴보고, 비슷한 특징에 대한 내 선호도를 낮추는 의견이에요.', '게임 특징 선호도 낮추기'],
    ['like', '재미있어요!', '이 게임의 특징을 살펴보고, 비슷한 특징에 대한 내 선호도를 높이는 의견이에요.', '게임 특징 선호도 높이기'],
    ['great_fit', '내 취향에 딱 맞아요!', '이 게임과 비슷한 게임을 더 자주 추천하도록 알려줘요.', '비슷한 게임 추천 높이기'],
    ['exclude', '이 게임은 추천받고 싶지 않아요', '다른 게임에는 영향을 주지 않고, 이 게임만 추천에서 제외해요.', '이 게임만 추천 제외']
  ];

  const choices = React.Children.toArray(options.map(([value, label, description, effect]) =>
    ctx.btn(
      <><span className="feedback-option-copy"><strong>{label}</strong><span>{description}</span></span><span className="feedback-option-effect">{effect}</span></>,
      'feedback-draft-choice',
      'feedback-option',
      `data-id="${id}" data-value="${value}" aria-pressed="${selected === value}"`
    )
  ));

  const reasons = selected === 'exclude'
    ? <section className="feedback-reasons" aria-labelledby="feedback-reason-title">
        <h4 id="feedback-reason-title">추천에서 제외하는 이유를 알려주세요.</h4>
        <p>선택한 이유는 이 게임을 제외하는 데에만 사용돼요.</p>
        <div className="feedback-reason-options">
          {React.Children.toArray([
            ['already_played', '이미 플레이한 게임이에요.'],
            ['not_interested', '관심 없는 게임이에요.']
          ].map(([value, label]) => ctx.btn(
            label, 'feedback-reason', 'feedback-reason',
            `data-id="${id}" data-value="${value}" aria-pressed="${reason === value}"`
          )))}
        </div>
      </section>
    : null;

  const hasSaved = Boolean(saved.choice || saved.sentiment || saved.played || saved.hidden);
  return ctx.openDialog('추천에 의견 남기기',
    <div className="dialog-body feedback-dialog">
      <div className="feedback-game-name">
        <span className="feedback-eyebrow">GAME FEEDBACK</span>
        <h3>{ctx.esc(game.title)}</h3>
        <p>어떤 점을 반영하면 좋을지 알려주세요.</p>
      </div>
      <div className="feedback-options" role="group" aria-label="게임 추천 피드백">{choices}</div>
      {reasons}
      <p className="feedback-note">같은 게임에서 선택을 바꾸면 이전 피드백을 새 선택으로 교체해 저장합니다.</p>
    </div>,
    <>{ctx.btn('선택 취소', 'close', 'btn ghost')}
      {hasSaved ? ctx.btn('피드백 삭제', 'feedback-clear', 'btn ghost', `data-id="${id}"`) : null}
      {ctx.btn('완료', 'feedback-save', 'btn primary', `data-id="${id}"`)}
    </>
  );
}
