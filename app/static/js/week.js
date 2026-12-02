const weekDays = document.querySelector('[data-swipe-period]');
if (weekDays) {
  let start;
  weekDays.addEventListener('touchstart', event => {
    const touch = event.touches[0];
    start = event.touches.length === 1 && !event.target.closest('a, button, input')
      ? { x: touch.clientX, y: touch.clientY } : null;
  }, { passive: true });
  weekDays.addEventListener('touchcancel', () => { start = null; }, { passive: true });
  weekDays.addEventListener('touchend', event => {
    if (!start) return;
    const touch = event.changedTouches[0];
    const dx = touch.clientX - start.x;
    const dy = touch.clientY - start.y;
    start = null;
    if (Math.abs(dx) >= 80 && Math.abs(dx) > 2 * Math.abs(dy)) {
      const direction = dx > 0 ? 'prev' : 'next';
      document.querySelector(`.period-nav a[rel="${direction}"]`)?.click();
    }
  }, { passive: true });
}
