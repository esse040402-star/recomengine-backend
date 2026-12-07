// Keep the chat's wheel input separate from the home page's snap scroll.
export function handleChatWheel(event) {
  if (event.ctrlKey) return false; // preserve browser pinch/zoom
  const chat = event.target?.closest?.('.natural-chat');
  if (!chat) return false;
  const thread = chat.querySelector('.natural-chat-thread');
  if (!thread) return false;
  // Suppress the default page scroll even at either chat boundary.
  if (event.cancelable !== false && !event.defaultPrevented) {
    event.preventDefault();
    const scale = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? thread.clientHeight : 1;
    const max = Math.max(0, thread.scrollHeight - thread.clientHeight);
    const next = thread.scrollTop + event.deltaY * scale;
    thread.scrollTop = Math.max(0, Math.min(max, next));
  }
  return true;
}
