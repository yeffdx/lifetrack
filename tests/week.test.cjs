const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');

test('el gesto semanal distingue navegación, desplazamiento y controles', () => {
  const handlers = {};
  const links = [];
  const list = { addEventListener: (name, handler) => { handlers[name] = handler; } };
  const document = { querySelector: selector => selector === '[data-swipe-period]'
    ? list : { click: () => links.push(selector) } };
  vm.runInNewContext(readFileSync('app/static/js/week.js', 'utf8'), { document });
  const swipe = (x, y, interactive = false) => {
    handlers.touchstart({ touches: [{ clientX: 200, clientY: 160 }],
      target: { closest: () => interactive } });
    handlers.touchend({ changedTouches: [{ clientX: x, clientY: y }] });
  };
  swipe(300, 300);
  swipe(100, 160, true);
  swipe(180, 160);
  assert.deepEqual(links, []);
  swipe(100, 162);
  swipe(300, 160);
  assert.deepEqual(links, ['.period-nav a[rel="next"]', '.period-nav a[rel="prev"]']);
});
