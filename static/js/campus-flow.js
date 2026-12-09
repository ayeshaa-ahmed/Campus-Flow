document.addEventListener('DOMContentLoaded', () => {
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

  document.querySelectorAll('[data-toggle-password]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const reveal = input.type === 'password';
      input.type = reveal ? 'text' : 'password';
      button.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
      button.innerHTML = `<i class="bi bi-eye${reveal ? '-slash' : ''}" aria-hidden="true"></i>`;
    });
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
