const showPageLoader = () => {
  const loader = document.querySelector('.page-loader');
  if (loader) loader.hidden = false;
};

const hidePageLoader = () => {
  const loader = document.querySelector('.page-loader');
  if (loader) loader.hidden = true;
};

window.addEventListener('pageshow', hidePageLoader);
window.addEventListener('beforeunload', showPageLoader);

document.addEventListener('DOMContentLoaded', () => {
  hidePageLoader();

  document.querySelectorAll('form').forEach((form) => {
    form.addEventListener('submit', () => {
      if (!form.target || form.target === '_self') showPageLoader();
    });
  });

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[href]');
    if (!link || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;

    const destination = new URL(link.href, window.location.href);
    if (!['http:', 'https:'].includes(destination.protocol)) return;
    if (destination.href === window.location.href) return;
    if (destination.origin === window.location.origin &&
        destination.pathname === window.location.pathname &&
        destination.search === window.location.search &&
        destination.hash) return;

    showPageLoader();
  });

  const toggle = document.getElementById('menuToggle');
  const sidebar = document.getElementById('sidebar');
  const backdrop = document.getElementById('sidebarBackdrop');
  const main = document.querySelector('.main-area');
  const skipLink = document.querySelector('.skip-link');
  const mobileNavigation = window.matchMedia('(max-width: 780px)');

  if (toggle && sidebar) {
    const syncNavigationState = () => {
      const isMobile = mobileNavigation.matches;
      const isOpen = isMobile && sidebar.classList.contains('open');

      // Keep off-screen drawer links and the obscured page out of keyboard navigation.
      sidebar.toggleAttribute('inert', isMobile && !isOpen);
      sidebar.setAttribute('aria-hidden', String(isMobile && !isOpen));
      main?.toggleAttribute('inert', isOpen);
      skipLink?.toggleAttribute('inert', isOpen);
      toggle.setAttribute('aria-expanded', String(isOpen));
      toggle.setAttribute('aria-label', isOpen ? 'Close navigation' : 'Open navigation');
      if (backdrop) backdrop.hidden = !isOpen;
      document.body.classList.toggle('navigation-open', isOpen);
    };

    const closeSidebar = (restoreFocus = false) => {
      sidebar.classList.remove('open');
      syncNavigationState();
      if (restoreFocus) toggle.focus();
    };

    // On desktop the sidebar is always available; when resized to mobile it closes safely.
    syncNavigationState();
    mobileNavigation.addEventListener('change', () => {
      sidebar.classList.remove('open');
      syncNavigationState();
    });

    toggle.addEventListener('click', () => {
      const willOpen = !sidebar.classList.contains('open');
      sidebar.classList.toggle('open', willOpen);
      syncNavigationState();
      if (willOpen) sidebar.querySelector('a')?.focus();
    });

    backdrop?.addEventListener('click', () => closeSidebar(true));
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && sidebar.classList.contains('open')) {
        closeSidebar(true);
      }
    });
    sidebar.querySelectorAll('a').forEach((link) => link.addEventListener('click', () => closeSidebar()));
  }

  const bindPasswordToggle = (button, input) => {
    button.addEventListener('click', () => {
      const reveal = input.type === 'password';
      input.type = reveal ? 'text' : 'password';
      button.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
      button.innerHTML = `<i class="bi bi-eye${reveal ? '-slash' : ''}" aria-hidden="true"></i>`;
    });
  };

  document.querySelectorAll('[data-toggle-password]').forEach((button) => {
    const input = document.getElementById(button.dataset.togglePassword);
    if (input) bindPasswordToggle(button, input);
  });

  document.querySelectorAll('input[type="password"]').forEach((input) => {
    const existingToggle = input.parentElement?.querySelector('.password-toggle');
    if (existingToggle) return;

    const wrapper = document.createElement('div');
    wrapper.className = 'password-toggle-wrap';
    input.parentNode.insertBefore(wrapper, input);
    wrapper.append(input);

    const button = document.createElement('button');
    button.className = 'password-toggle';
    button.type = 'button';
    button.setAttribute('aria-label', 'Show password');
    button.innerHTML = '<i class="bi bi-eye" aria-hidden="true"></i>';
    wrapper.append(button);
    bindPasswordToggle(button, input);
  });

  // Counters start from server-rendered data and animate only when motion is allowed.
  const motionReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!motionReduced) {
    document.querySelectorAll('[data-count-up]').forEach((element) => {
      const target = Number(element.dataset.countUp);
      if (!Number.isFinite(target) || target <= 0) return;
      const duration = 650;
      const start = performance.now();
      const animate = (now) => {
        const progress = Math.min((now - start) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        element.textContent = String(Math.round(target * eased));
        if (progress < 1) window.requestAnimationFrame(animate);
        else element.textContent = element.dataset.countUp;
      };
      element.textContent = '0';
      window.requestAnimationFrame(animate);
    });
  }
});
