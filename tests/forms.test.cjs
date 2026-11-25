const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const source = readFileSync('app/static/js/forms.js', 'utf8');

function setup() {
  const events = {};
  const status = { value: '', addEventListener: (_, action) => { events.change = action; } };
  const groups = Object.fromEntries(['reason', 'reschedule', 'outside'].map(key => {
    const control = {};
    return [`[data-${key}-fields]`, { control, querySelector: () => control }];
  }));
  const review = { querySelector: key => key === '[data-review-status]' ? status : groups[key] };
  const attributes = {};
  const button = { textContent: 'Guardar', dataset: {}, setAttribute() {}, removeAttribute() {} };
  const form = {
    dataset: {}, setAttribute: (key, value) => { attributes[key] = value; },
    removeAttribute: key => { delete attributes[key]; },
    addEventListener: (_, action) => { events.submit = action; },
    querySelectorAll: () => [button],
  };
  vm.runInNewContext(source, {
    document: {
      querySelector: () => null,
      querySelectorAll: query => query === '[data-review-form]' ? [review]
        : query === 'form[method="post"]' ? [form]
          : attributes['aria-busy'] ? [form] : [],
      addEventListener: (name, action) => { events[name] = action; },
    },
    window: { addEventListener: (name, action) => { events[name] = action; } },
  });
  events.DOMContentLoaded();
  return { events, status, groups, form, button, attributes };
}

test('review enables only fields relevant to the chosen outcome', () => {
  const { events, status, groups } = setup();
  status.value = 'rescheduled';
  events.change();
  assert.equal(groups['[data-reason-fields]'].hidden, false);
  assert.equal(groups['[data-reschedule-fields]'].control.required, true);
  assert.equal(groups['[data-outside-fields]'].control.disabled, true);
  status.value = 'performed';
  events.change();
  assert.equal(groups['[data-reason-fields]'].control.disabled, true);
  assert.equal(groups['[data-reschedule-fields]'].control.disabled, true);
  assert.equal(groups['[data-outside-fields]'].hidden, false);
});

test('submit blocks repeat sends, honors cancellation and resets on browser back', () => {
  const { events, form, button, attributes } = setup();
  events.submit({ defaultPrevented: true });
  assert.equal(form.dataset.sending, undefined);
  events.submit({ defaultPrevented: false, submitter: button });
  assert.equal(attributes['aria-busy'], 'true');
  assert.equal(button.textContent, 'Guardando…');
  let prevented = false;
  events.submit({ defaultPrevented: false, preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);
  events.pageshow();
  assert.equal(form.dataset.sending, undefined);
  assert.equal(button.textContent, 'Guardar');
});
