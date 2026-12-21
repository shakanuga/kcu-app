// KCU – kleine Helfer: Mehr-Menü, Lightbox, Alle-Auswahl, Bestätigungen, Schnellbeträge
(function () {
  // Mehr-Menü (Handy)
  const more = document.querySelector('[data-more]');
  const sheet = document.querySelector('.moresheet');
  if (more && sheet) {
    more.addEventListener('click', e => { e.preventDefault(); sheet.hidden = !sheet.hidden; });
    sheet.addEventListener('click', e => { if (e.target === sheet) sheet.hidden = true; });
  }

  // Bestätigung vor dem Löschen
  document.querySelectorAll('form[data-confirm]').forEach(f => {
    f.addEventListener('submit', e => { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });
  document.querySelectorAll('[data-confirm-btn]').forEach(b => {
    b.addEventListener('click', e => { if (!confirm(b.dataset.confirmBtn)) e.preventDefault(); });
  });

  // "Alle" bei den Mitglieder-Chips
  document.querySelectorAll('[data-chips-all]').forEach(btn => {
    btn.addEventListener('click', () => {
      const boxes = btn.closest('[data-chips]').querySelectorAll('input[type=checkbox]');
      const all = [...boxes].every(b => b.checked);
      boxes.forEach(b => { b.checked = !all; });
      btn.textContent = all ? 'Alle' : 'Keine';
    });
  });

  // Schnellbeträge in der Kasse
  document.querySelectorAll('[data-set-amount]').forEach(btn => {
    btn.addEventListener('click', () => {
      const input = btn.closest('form').querySelector('[data-amount]');
      const v = parseFloat(btn.dataset.setAmount || '0');
      if (input) input.value = v.toFixed(2).replace('.', ',');
    });
  });

  // Desktop-"Mehr"-Menü schließen bei Klick daneben
  document.addEventListener('click', e => {
    document.querySelectorAll('details.navmore[open]').forEach(d => { if (!d.contains(e.target)) d.open = false; });
  });

  // Zu-/Absage: Grund-Feld bei "Kann nicht" hervorheben und Pflicht machen
  document.querySelectorAll('form[data-rsvp]').forEach(f => {
    const reason = f.querySelector('[name=reason]');
    const sync = () => {
      const st = (f.querySelector('[name=status]:checked') || {}).value;
      f.classList.toggle('picked', !!st);
      f.dataset.status = st || '';
      if (reason) {
        reason.required = st === 'nein';
        reason.placeholder = st === 'nein' ? 'Grund der Absage (Pflicht)' : 'Bemerkung (optional)';
      }
    };
    f.querySelectorAll('[name=status]').forEach(r => r.addEventListener('change', () => {
      sync();
      // Zusage ohne Bemerkung direkt absenden
      if (r.value !== 'nein' && reason && !reason.value) f.requestSubmit ? f.requestSubmit() : f.submit();
      else if (r.value === 'nein' && reason) reason.focus();
    }));
    sync();
  });

  // Abstimmungs-Formular: weitere Antworten, Datum -> Text
  const wd = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
  function bindDate(row) {
    const d = row.querySelector('.opt-date'), t = row.querySelector('[name=options]');
    if (!d || !t) return;
    d.addEventListener('change', () => {
      if (!d.value) return;
      const x = new Date(d.value + 'T12:00:00');
      t.value = wd[x.getDay()] + '., ' + String(x.getDate()).padStart(2, '0') + '.' + String(x.getMonth() + 1).padStart(2, '0') + '.' + x.getFullYear();
    });
  }
  document.querySelectorAll('[data-options]').forEach(fs => {
    fs.querySelectorAll('.opt-row').forEach(bindDate);
    const add = fs.querySelector('[data-add-option]');
    add && add.addEventListener('click', () => {
      const rows = fs.querySelectorAll('.opt-row');
      const row = rows[rows.length - 1].cloneNode(true);
      row.querySelectorAll('input').forEach(i => { i.value = ''; });
      row.querySelector('[name=options]').placeholder = 'Antwort ' + (rows.length + 1);
      fs.insertBefore(row, add);
      bindDate(row);
      row.querySelector('input').focus();
    });
  });

  // Kicker: Ergebnis-Eingabe mit +/- und "Sieg"-Knopf
  document.querySelectorAll('[data-score-form]').forEach(f => {
    const ziel = parseInt(f.dataset.ziel || '10', 10);
    const inputs = f.querySelectorAll('input[type=number]');
    f.querySelectorAll('[data-step]').forEach(b => b.addEventListener('click', () => {
      const i = b.parentElement.querySelector('input');
      i.value = Math.max(0, Math.min(99, (parseInt(i.value, 10) || 0) + parseInt(b.dataset.step, 10)));
    }));
    f.querySelectorAll('[data-win]').forEach((b, idx) => b.addEventListener('click', () => {
      inputs[idx].value = ziel;
      const other = inputs[1 - idx];
      if (other.value === '' || parseInt(other.value, 10) >= ziel) { other.value = ''; other.focus(); }
    }));
  });

  // Kicker: Felder je nach Modus ein-/ausblenden
  document.querySelectorAll('[data-tournament-form]').forEach(f => {
    const sync = () => {
      const mode = (f.querySelector('[name=mode]:checked') || {}).value;
      const entry = (f.querySelector('[name=entry]:checked') || {}).value || 'einzel';
      f.querySelectorAll('[data-only]').forEach(el => {
        const okMode = el.dataset.only.split(' ').includes(mode);
        const okEntry = !el.dataset.entry || el.dataset.entry === entry;
        el.hidden = !(okMode && okEntry);
        el.querySelectorAll('input, select, textarea').forEach(i => { i.disabled = el.hidden; });
      });
    };
    f.querySelectorAll('[name=mode], [name=entry]').forEach(r => r.addEventListener('change', sync));
    sync();
  });

  // Formulare mit Umschalter: Felder mit data-when nur bei passender Auswahl zeigen
  document.querySelectorAll('[data-switch]').forEach(f => {
    const name = f.dataset.switch;
    const sync = () => {
      const v = (f.querySelector(`[name="${name}"]:checked`) || {}).value;
      f.querySelectorAll('[data-when]').forEach(el => { el.hidden = el.dataset.when !== v; });
    };
    f.querySelectorAll(`[name="${name}"]`).forEach(r => r.addEventListener('change', sync));
    sync();
  });

  // Wahl: Anzahl der frei werdenden Plätze ins Feld „Plätze“ übernehmen
  document.querySelectorAll('[data-count-into]').forEach(box => {
    const target = box.closest('form').querySelector('[data-seats]');
    const upd = () => { const n = box.querySelectorAll('input:checked').length; if (target && n) target.value = n; };
    box.querySelectorAll('input').forEach(i => i.addEventListener('change', upd));
  });

  // Kicker: Spielzeit-Timer (läuft auf allen Geräten synchron, Zeit kommt vom Server)
  let clockOffset = 0;
  let audioCtx = null;
  const unlockAudio = () => { try { audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)(); audioCtx.resume(); } catch (e) { /* kein Ton */ } };
  document.addEventListener('click', unlockAudio, { once: true });
  const beep = () => {
    if (!audioCtx) return;
    [0, 0.35, 0.7].forEach(t => {
      const o = audioCtx.createOscillator(), g = audioCtx.createGain();
      o.frequency.value = 880; g.gain.value = 0.25;
      o.connect(g); g.connect(audioCtx.destination);
      o.start(audioCtx.currentTime + t); o.stop(audioCtx.currentTime + t + 0.22);
    });
    if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
  };
  const applyTimer = (tm, now) => {
    if (!tm) return;
    if (now) clockOffset = now - Date.now();
    document.querySelectorAll('[data-timer]').forEach(el => {
      el.dataset.dur = tm.dur; el.dataset.ends = tm.ends || ''; el.dataset.left = (tm.left === null || tm.left === undefined) ? '' : tm.left;
    });
    document.querySelectorAll('[data-timer-dur]').forEach(sel => { if (document.activeElement !== sel && tm.dur) sel.value = tm.dur; });
  };
  const paintTimers = () => {
    let running = false;
    document.querySelectorAll('[data-timer]').forEach(el => {
      const dur = +el.dataset.dur || 0, ends = +el.dataset.ends || 0, left = el.dataset.left;
      let rem = ends ? (ends - (Date.now() + clockOffset)) / 1000 : (left !== '' ? +left : dur);
      rem = Math.max(0, rem);
      const s = Math.ceil(rem);
      el.querySelector('[data-timer-text]').textContent = rem <= 0 && ends ? 'Zeit!' : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
      el.classList.toggle('running', !!ends && rem > 0);
      el.classList.toggle('warn', !!ends && rem > 0 && rem <= 15);
      el.classList.toggle('done', !!ends && rem <= 0);
      el.classList.toggle('paused', !ends && left !== '');
      if (ends && rem <= 0 && !el.dataset.beeped) { el.dataset.beeped = '1'; beep(); }
      if (!ends) delete el.dataset.beeped;
      if (ends && rem > 0) running = true;
    });
    document.querySelectorAll('[data-show-when]').forEach(b => { b.hidden = (b.dataset.showWhen === 'running') !== running; });
  };
  if (document.querySelector('[data-timer], [data-timer-form]')) setInterval(paintTimers, 250);
  document.querySelectorAll('[data-timer-form]').forEach(f => {
    const send = async (extra) => {
      const fd = new FormData(f);
      Object.entries(extra || {}).forEach(([k, v]) => fd.set(k, v));
      try {
        const r = await fetch(f.action, { method: 'POST', body: fd, headers: { 'X-Requested-With': 'fetch' }, credentials: 'same-origin' });
        if (r.ok) { const j = await r.json(); applyTimer(j.timer, j.now); paintTimers(); }
      } catch (e) { f.submit(); }
    };
    f.addEventListener('submit', e => { e.preventDefault(); send({ a: (e.submitter && e.submitter.value) || '' }); });
    f.querySelectorAll('[data-timer-dur]').forEach(sel => sel.addEventListener('change', () => send({ a: '' })));
    // andere Handys sehen Start/Pause innerhalb weniger Sekunden
    const sync = async () => {
      try { const r = await fetch(f.dataset.status, { cache: 'no-store', credentials: 'same-origin' }); if (r.ok) { const j = await r.json(); applyTimer(j.timer, j.now); } } catch (e) { /* egal */ }
      setTimeout(sync, 3000);
    };
    sync();
  });

  // Kicker: TV-Ansicht aktualisiert sich selbst, sobald ein Ergebnis eingetragen wurde
  const tv = document.getElementById('tv');
  if (tv) {
    let last = null;
    const poll = async () => {
      try {
        const r = await fetch(tv.dataset.status, { cache: 'no-store', credentials: 'same-origin' });
        if (r.ok) {
          const j = await r.json();
          const v = j.v;
          applyTimer(j.timer, j.now);
          if (last !== null && v !== last) {
            const h = await fetch(tv.dataset.src, { cache: 'no-store', credentials: 'same-origin' });
            if (h.ok) { tv.innerHTML = await h.text(); applyTimer(j.timer, j.now); }
          }
          last = v;
        }
      } catch (e) { /* Netz kurz weg – nächster Versuch */ }
      setTimeout(poll, 3000);
    };
    poll();
    const fs = document.querySelector('[data-fullscreen]');
    fs && fs.addEventListener('click', () => {
      if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen();
    });
  }

  // Push-Benachrichtigungen
  const pushSupported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window && window.isSecureContext;
  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  const swReady = pushSupported ? navigator.serviceWorker.register('/sw.js', { scope: '/' }).then(() => navigator.serviceWorker.ready).catch(() => null) : Promise.resolve(null);
  const keyBytes = b64 => {
    const pad = '='.repeat((4 - b64.length % 4) % 4);
    const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from([...raw].map(c => c.charCodeAt(0)));
  };
  async function subscribe(card) {
    const reg = await swReady;
    if (!reg) throw new Error('Service Worker fehlt');
    const perm = await Notification.requestPermission();
    if (perm !== 'granted') throw new Error('Mitteilungen wurden nicht erlaubt');
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(card.dataset.vapid) });
    const label = (isIOS ? 'iPhone/iPad' : /android/i.test(navigator.userAgent) ? 'Android' : 'Browser') + ' · ' + new Date().toLocaleDateString('de-DE');
    const r = await fetch(card.dataset.subUrl, { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
      body: JSON.stringify({ subscription: sub.toJSON(), label }) });
    if (!r.ok) throw new Error('Server hat das Abo abgelehnt');
    return sub;
  }
  const card = document.getElementById('push-card');
  if (card) {
    const state = card.querySelector('[data-push-state]');
    const on = card.querySelector('[data-push-on]'), off = card.querySelector('[data-push-off]');
    const render = async () => {
      if (!window.isSecureContext) { state.textContent = 'Nicht verfügbar (keine sichere Verbindung).'; card.querySelector('[data-insecure-hint]').hidden = false; return; }
      if (!pushSupported) {
        state.textContent = isIOS && !standalone ? 'Erst zum Home-Bildschirm hinzufügen.' : 'Dieser Browser unterstützt keine Push-Nachrichten.';
        card.querySelector('[data-ios-hint]').hidden = !isIOS; return;
      }
      const reg = await swReady;
      const sub = reg && await reg.pushManager.getSubscription();
      if (Notification.permission === 'denied') { state.textContent = '🚫 Mitteilungen sind für diese Seite im Browser blockiert – in den Browser-/Handy-Einstellungen erlauben.'; on.hidden = off.hidden = true; return; }
      state.textContent = sub ? '✅ Aktiv auf diesem Gerät.' : 'Auf diesem Gerät noch nicht aktiv.';
      on.hidden = !!sub; off.hidden = !sub;
      card.querySelector('[data-ios-hint]').hidden = !(isIOS && !standalone);
    };
    on.addEventListener('click', async () => {
      on.disabled = true; state.textContent = 'Aktiviere …';
      try { await subscribe(card); location.reload(); } catch (e) { state.textContent = '⚠ ' + e.message; on.disabled = false; }
    });
    off.addEventListener('click', async () => {
      const reg = await swReady; const sub = reg && await reg.pushManager.getSubscription();
      if (sub) {
        await fetch(card.dataset.unsubUrl, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf }, body: JSON.stringify({ endpoint: sub.endpoint }) });
        await sub.unsubscribe();
      }
      location.reload();
    });
    render();
  }
  // Hinweis auf der Startseite, solange Push auf diesem Gerät nicht aktiv ist
  const prompt = document.querySelector('[data-push-prompt]');
  if (prompt && pushSupported) {
    let dismissed = false;
    try { dismissed = localStorage.getItem('kcu-push-dismissed') === '1'; } catch (e) { /* egal */ }
    swReady.then(reg => reg && reg.pushManager.getSubscription()).then(sub => {
      if (!sub && !dismissed && Notification.permission === 'default') prompt.hidden = false;
    });
    const x = prompt.querySelector('[data-dismiss]');
    x && x.addEventListener('click', e => { e.preventDefault(); prompt.hidden = true; try { localStorage.setItem('kcu-push-dismissed', '1'); } catch (er) { /* egal */ } });
  } else if (prompt && isIOS && !standalone && window.isSecureContext) {
    let dismissed = false;
    try { dismissed = localStorage.getItem('kcu-push-dismissed') === '1'; } catch (e) { /* egal */ }
    if (!dismissed) prompt.hidden = false;
  }

  // Jahresrückblick: läuft wie eine Story von selbst mit (Tippen rechts = weiter, links = zurück, gedrückt halten = Pause)
  const wr = document.querySelector('[data-wrapped]');
  if (wr) {
    const slides = [...wr.querySelectorAll('.wr-slide')];
    const bar = document.querySelector('[data-wr-progress]');
    bar.innerHTML = slides.map(() => '<i><b></b></i>').join('');
    const dots = [...bar.children];
    const secs = Math.max(3, parseFloat(wr.dataset.secs || '7'));
    const audio = document.querySelector('[data-wr-audio]');
    const mute = document.querySelector('[data-wr-mute]');
    let idx = 0, playing = false, paused = false, elapsed = 0, last = 0, holdTimer = null, held = false;
    let muted = false, musicOn = false;
    try { muted = localStorage.getItem('kcu-wr-mute') === '1'; } catch (e) { /* egal */ }

    const cur = () => Math.round(wr.scrollLeft / wr.clientWidth);
    const paint = () => dots.forEach((d, i) => {
      d.classList.toggle('on', i < idx);
      d.firstChild.style.width = i < idx ? '100%' : i === idx ? Math.min(100, 100 * elapsed / (secs * 1000)) + '%' : '0';
    });
    const go = i => {
      idx = Math.max(0, Math.min(slides.length - 1, i));
      elapsed = 0;
      wr.scrollTo({ left: idx * wr.clientWidth, behavior: 'smooth' });
      paint();
      if (idx === slides.length - 1) fadeTo(0.25, 4000);
    };
    // Lautstärke sanft ändern
    let fadeRaf = null;
    const fadeTo = (vol, ms) => {
      if (!audio) return;
      cancelAnimationFrame(fadeRaf);
      const v0 = audio.volume, t0 = performance.now();
      const step = now => { const k = Math.min(1, (now - t0) / ms); audio.volume = v0 + (vol - v0) * k; if (k < 1) fadeRaf = requestAnimationFrame(step); };
      fadeRaf = requestAnimationFrame(step);
    };
    const startMusic = () => {
      if (!audio || muted || musicOn) return;
      musicOn = true;
      const st = parseFloat(audio.dataset.start || '0');
      if (st > 0 && audio.currentTime < st) { try { audio.currentTime = st; } catch (e) { /* noch nicht geladen */ } }
      audio.volume = 0;
      audio.play().then(() => fadeTo(0.8, 2000)).catch(() => { musicOn = false; });
    };
    const tick = now => {
      if (playing && !paused && !document.hidden) {
        elapsed += now - last;
        if (elapsed >= secs * 1000 && idx < slides.length - 1) go(idx + 1);
        paint();
      }
      last = now;
      requestAnimationFrame(tick);
    };
    const begin = () => { if (!playing) { playing = true; last = performance.now(); requestAnimationFrame(tick); } startMusic(); };

    wr.addEventListener('pointerdown', e => {
      if (e.target.closest('a,button')) return;
      held = false;
      holdTimer = setTimeout(() => { held = true; paused = true; if (audio && musicOn) fadeTo(0.3, 300); }, 350);
    });
    const release = () => { clearTimeout(holdTimer); if (held) { paused = false; if (audio && musicOn) fadeTo(idx === slides.length - 1 ? 0.25 : 0.8, 400); } };
    wr.addEventListener('pointerup', release);
    wr.addEventListener('pointercancel', release);
    wr.addEventListener('click', e => {
      if (e.target.closest('a,button')) return;
      if (held) { held = false; return; }
      if (!playing) { begin(); go(1); return; }
      go(idx + (e.clientX < window.innerWidth * 0.3 ? -1 : 1));
    });
    // Wischen: Position übernehmen, Timer neu starten
    let scrollT = null;
    wr.addEventListener('scroll', () => {
      clearTimeout(scrollT);
      scrollT = setTimeout(() => { const c = cur(); if (c !== idx) { idx = c; elapsed = 0; paint(); begin(); if (idx === slides.length - 1) fadeTo(0.25, 4000); } }, 120);
    }, { passive: true });
    document.addEventListener('keydown', e => {
      if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); begin(); go(idx + 1); }
      if (e.key === 'ArrowLeft') go(idx - 1);
    });
    if (audio && mute) {
      const paintMute = () => { mute.textContent = muted ? '🔇' : '🔊'; mute.classList.toggle('off', muted); };
      mute.addEventListener('click', e => {
        e.stopPropagation();
        muted = !muted;
        try { localStorage.setItem('kcu-wr-mute', muted ? '1' : '0'); } catch (err) { /* egal */ }
        if (muted) { audio.pause(); musicOn = false; } else { begin(); }
        paintMute();
      });
      paintMute();
    }
    paint();
  }

  // Kopieren-Knöpfe
  document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', async () => {
    const el = document.querySelector(b.dataset.copy);
    try { await navigator.clipboard.writeText(el.value); } catch (e) { el.select(); document.execCommand('copy'); }
    const t = b.textContent; b.textContent = 'Kopiert ✓'; setTimeout(() => { b.textContent = t; }, 1600);
  }));

  // Lightbox für Galerie und Museum
  const links = [...document.querySelectorAll('[data-lightbox]')];
  if (!links.length) return;
  let idx = 0, box = null;

  function show(i) {
    idx = (i + links.length) % links.length;
    const a = links[idx];
    box.querySelector('img').src = a.getAttribute('href');
    box.querySelector('.lb-cap').textContent = (a.dataset.caption || '') + '  ' + (idx + 1) + '/' + links.length;
    box.querySelector('.lb-dl').href = a.dataset.original || a.getAttribute('href');
  }
  function close() { if (box) { box.remove(); box = null; document.removeEventListener('keydown', key); } }
  function key(e) {
    if (e.key === 'Escape') close();
    if (e.key === 'ArrowRight') show(idx + 1);
    if (e.key === 'ArrowLeft') show(idx - 1);
  }
  function open(i) {
    box = document.createElement('div');
    box.className = 'lightbox';
    box.innerHTML = '<img alt=""><button class="lb-close" aria-label="Schließen">✕</button>' +
      (links.length > 1 ? '<button class="lb-btn lb-prev" aria-label="Zurück">‹</button><button class="lb-btn lb-next" aria-label="Weiter">›</button>' : '') +
      '<div class="lb-bar"><span class="lb-cap"></span><a class="lb-dl" href="#" download>⬇ Original herunterladen</a></div>';
    document.body.appendChild(box);
    box.addEventListener('click', e => { if (e.target === box) close(); });
    box.querySelector('.lb-close').onclick = close;
    const p = box.querySelector('.lb-prev'), n = box.querySelector('.lb-next');
    if (p) p.onclick = () => show(idx - 1);
    if (n) n.onclick = () => show(idx + 1);
    let sx = null;
    box.addEventListener('touchstart', e => { sx = e.touches[0].clientX; }, { passive: true });
    box.addEventListener('touchend', e => {
      if (sx === null) return;
      const dx = e.changedTouches[0].clientX - sx;
      if (Math.abs(dx) > 50) show(idx + (dx < 0 ? 1 : -1));
      sx = null;
    });
    document.addEventListener('keydown', key);
    show(i);
  }
  links.forEach((a, i) => a.addEventListener('click', e => { e.preventDefault(); open(i); }));
})();
