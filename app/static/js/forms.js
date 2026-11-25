(() => {
  // Sin JavaScript los formularios siguen enviándose al servidor.
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-review-form]').forEach(form => {
      const status = form.querySelector('[data-review-status]');
      const update = () => {
        const performed = status.value === 'performed';
        const rescheduled = status.value === 'rescheduled';
        const reasonGroup = form.querySelector('[data-reason-fields]');
        const dateGroup = form.querySelector('[data-reschedule-fields]');
        const outsideGroup = form.querySelector('[data-outside-fields]');
        reasonGroup.hidden = performed || !status.value;
        reasonGroup.querySelector('select').disabled = reasonGroup.hidden;
        reasonGroup.querySelector('select').required = !reasonGroup.hidden;
        dateGroup.hidden = !rescheduled;
        dateGroup.querySelector('input').disabled = !rescheduled;
        dateGroup.querySelector('input').required = rescheduled;
        outsideGroup.hidden = !performed;
        outsideGroup.querySelector('input').disabled = !performed;
      };
      status.addEventListener('change', update);
      update();
    });
    const timezone = document.querySelector('[data-timezone-input]');
    if (timezone && !timezone.value) {
      try { timezone.value = Intl.DateTimeFormat().resolvedOptions().timeZone; }
      catch { /* Se puede escribir la zona a mano. */ }
    }
    document.querySelector('[data-error-summary]')?.focus();
    document.querySelectorAll('form[method="post"]').forEach(form => {
      form.addEventListener('submit', event => {
        if (event.defaultPrevented) return;
        if (form.dataset.sending === 'true') {
          event.preventDefault();
          return;
        }
        form.dataset.sending = 'true';
        form.setAttribute('aria-busy', 'true');
        const button = event.submitter;
        if (button) {
          button.dataset.originalText = button.textContent;
          button.textContent = button.dataset.pendingText || 'Guardando…';
          // No deshabilitamos el botón: su nombre/valor puede formar parte del POST.
          button.setAttribute('aria-disabled', 'true');
        }
        const message = document.querySelector('[data-submit-status]');
        if (message) message.textContent = 'Guardando tus cambios.';
      });
    });
  });
  // Volver atrás puede restaurar el DOM con el estado de envío anterior.
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('form[aria-busy="true"]').forEach(form => {
      delete form.dataset.sending;
      form.removeAttribute('aria-busy');
      form.querySelectorAll('[data-original-text]').forEach(button => {
        button.textContent = button.dataset.originalText;
        button.removeAttribute('aria-disabled');
      });
    });
  });
})();
