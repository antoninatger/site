// antoninatger.com — menu mobile, menu Jeux, apparitions au défilement, vidéos chargées au clic, formulaires.
(function () {
  var toggle = document.querySelector('.nav-toggle');
  var nav = document.querySelector('.nav');
  if (toggle && nav) {
    toggle.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  // Menu Jeux : clic (et survol sur ordinateur) ; Échap ou clic ailleurs pour fermer
  var mj = document.querySelector('.menu-jeux'), bj = mj && mj.querySelector('.menu-jeux__bouton');
  if (mj && bj) {
    var survol = window.matchMedia('(hover: hover) and (min-width: 901px)');
    var ouvrir = function () { mj.classList.add('ouvert'); bj.setAttribute('aria-expanded', 'true'); };
    var fermer = function () { mj.classList.remove('ouvert'); bj.setAttribute('aria-expanded', 'false'); };
    bj.addEventListener('click', function () { mj.classList.contains('ouvert') ? fermer() : ouvrir(); });
    mj.addEventListener('mouseenter', function () { if (survol.matches) ouvrir(); });
    mj.addEventListener('mouseleave', function () { if (survol.matches) fermer(); });
    document.addEventListener('click', function (e) { if (!mj.contains(e.target)) fermer(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && mj.classList.contains('ouvert')) { fermer(); bj.focus(); } });
  }

  // Barre de lecture et ombre de l'en-tête
  var barre = document.querySelector('.progression'), entete = document.querySelector('.site-header'), attente = false;
  var fils = Array.prototype.slice.call(document.querySelectorAll('[data-fil]'));
  function defile() {
    attente = false;
    var y = window.scrollY, H = document.documentElement.scrollHeight - window.innerHeight;
    if (barre) barre.style.transform = 'scaleX(' + (H > 0 ? y / H : 0) + ')';
    if (entete) entete.classList.toggle('defile', y > 10);
    fils.forEach(function (f) {
      var r = f.getBoundingClientRect(), p = (window.innerHeight * 0.75 - r.top) / r.height;
      f.style.setProperty('--p', p < 0 ? 0 : p > 1 ? 1 : p);
    });
  }
  window.addEventListener('scroll', function () { if (!attente) { attente = true; requestAnimationFrame(defile); } }, { passive: true });
  defile();

  // Titres découpés en mots (data-mots)
  document.querySelectorAll('[data-mots]').forEach(function (el) {
    var i = 0;
    (function decoupe(n) {
      Array.prototype.slice.call(n.childNodes).forEach(function (c) {
        if (c.nodeType === 3) {
          var f = document.createDocumentFragment();
          c.textContent.split(/(\s+)/).forEach(function (mot) {
            if (!mot) return;
            if (/^\s+$/.test(mot)) { f.appendChild(document.createTextNode(mot)); return; }
            var m = document.createElement('span'); m.className = 'm';
            var s = document.createElement('span'); s.textContent = mot; s.style.setProperty('--i', i++);
            m.appendChild(s); f.appendChild(m);
          });
          n.replaceChild(f, c);
        } else if (c.nodeType === 1) decoupe(c);
      });
    })(el);
  });

  // Apparitions à l'entrée dans l'écran
  var cibles = document.querySelectorAll('[data-rv], [data-mots], [data-rv-clip], [data-rv-etape]');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('vu'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0.05 });
    cibles.forEach(function (el) { io.observe(el); });
  } else cibles.forEach(function (el) { el.classList.add('vu'); });

  // Compteurs (data-compte) : de 0 au nombre quand ils arrivent à l'écran
  if (document.documentElement.classList.contains('anim') && 'IntersectionObserver' in window) {
    var ioC = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        ioC.unobserve(e.target);
        var el = e.target, fin = +el.dataset.compte, suf = el.dataset.suffixe || '', t0 = null;
        (function pas(t) {
          if (!t0) t0 = t;
          var p = Math.min(1, (t - t0) / 1600), v = Math.round(fin * (1 - Math.pow(1 - p, 3)));
          el.textContent = v + (p === 1 ? suf : '');
          if (p < 1) requestAnimationFrame(pas);
        })(performance.now());
      });
    }, { threshold: 0.6 });
    document.querySelectorAll('[data-compte]').forEach(function (el) { el.textContent = '0'; ioC.observe(el); });
  }
  // Vidéos YouTube : une vignette, l'iframe n'arrive qu'au clic (pas de traceur avant).
  document.querySelectorAll('.video[data-id]').forEach(function (v) {
    var lien = v.querySelector('.video-lien');
    if (!lien) return;
    lien.addEventListener('click', function (e) {
      e.preventDefault();
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + v.dataset.id + '?autoplay=1&rel=0';
      f.allow = 'accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture';
      f.allowFullscreen = true;
      f.title = lien.getAttribute('aria-label') || 'Vidéo';
      v.innerHTML = '';
      v.appendChild(f);
    });
  });
  // Formulaires (Web3Forms) : envoi sans quitter la page, objet du mail composé à partir des champs
  // pour qu'on le reconnaisse dans Outlook. Sans JavaScript, Web3Forms renvoie sur la page avec ?envoye=1.
  Array.prototype.forEach.call(document.querySelectorAll('form[data-web3]'), function (form) {
    form.addEventListener('submit', function (e) {
      if (!window.fetch || !window.FormData) return;
      e.preventDefault();
      var bouton = form.querySelector('[type="submit"]'), texteBouton = bouton ? bouton.textContent : '';
      var donnees = {};
      new FormData(form).forEach(function (v, k) { donnees[k] = typeof v === 'string' ? v.trim() : v; });
      if (donnees.botcheck) return;                       // robot : on ne fait rien
      var erreur = form.querySelector('.form-erreur');
      var signaler = function (texte) {
        if (!erreur) { erreur = document.createElement('p'); erreur.className = 'alerte form-erreur'; erreur.setAttribute('role', 'alert'); form.appendChild(erreur); }
        erreur.textContent = texte;
        erreur.hidden = false;
      };
      // case « Je ne suis pas un robot » (hCaptcha via Web3Forms) : rien ne part tant qu'elle n'est pas cochée.
      // Si le script hCaptcha n'a pas pu se charger (bloqueur, réseau), on n'empêche pas l'envoi ici :
      // c'est Web3Forms qui tranche, pour ne pas laisser quelqu'un devant une case qui n'existe pas.
      var captcha = window.hcaptcha ? form.querySelector('.h-captcha') : null;
      if (captcha && !donnees['h-captcha-response']) {
        signaler("Cochez d'abord la case « Je ne suis pas un robot », juste au-dessus du bouton.");
        return;
      }
      delete donnees.botcheck; delete donnees.redirect;
      var morceaux = (form.getAttribute('data-objet-champs') || '').split(' ').map(function (k) { return donnees[k]; }).filter(Boolean);
      donnees.subject = form.getAttribute('data-web3') + ' ' + (morceaux.join(' | ') || 'Message depuis antoninatger.com');
      if (donnees.nom) donnees.name = donnees.nom;
      if (erreur) erreur.hidden = true;
      if (bouton) { bouton.disabled = true; bouton.textContent = 'Envoi…'; }
      // commentaire : le serveur fournit un lien « Publier » signé, ajouté au mail (si le serveur ne répond pas, le mail part quand même)
      var serveur = form.getAttribute('data-serveur');
      var lien = !serveur ? Promise.resolve(null) : Promise.race([
        fetch(serveur.replace(/\/$/, '') + '/commentaire', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(donnees) })
          .then(function (r) { return r.ok ? r.json() : null; }).then(function (r) { return r && r.lien; }),
        new Promise(function (ok) { setTimeout(function () { ok(null); }, 6000); })
      ]).catch(function () { return null; });
      lien.then(function (l) {
        if (l) donnees.message = donnees.message + '\n\n----------\nPour publier ce commentaire sur le site, un clic : ' + l;
        return fetch(form.action, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(donnees) });
      })
        .then(function (r) { return r.json(); })
        .then(function (r) {
          if (!r.success) throw new Error(r.message || 'refus');
          form.hidden = true;
          var m = form.parentNode.querySelector('[data-message-envoye]');
          if (m) { m.hidden = false; m.focus && m.setAttribute('tabindex', '-1'); m.focus && m.focus(); }
        })
        .catch(function () {
          if (bouton) { bouton.disabled = false; bouton.textContent = texteBouton; }
          // la validation hCaptcha ne sert qu'une fois : on remet la case à zéro pour le nouvel essai
          if (captcha && window.hcaptcha) { try { window.hcaptcha.reset(); } catch (x) {} }
          signaler(captcha
            ? "Le message n'est pas parti. Recochez la case « Je ne suis pas un robot » puis réessayez ; votre texte est toujours là."
            : "Le message n'est pas parti (connexion ou service indisponible). Réessayez dans un instant ; votre texte est toujours là.");
        });
    });
  });
  // Formulaires sans JavaScript : Web3Forms renvoie sur la page avec ?envoye=1 (champ « redirect »).
  var q = new URLSearchParams(location.search);
  if (q.get('envoye')) {
    var m = document.querySelector('[data-message-envoye]');
    if (m) { m.hidden = false; m.scrollIntoView({ block: 'center' }); }
  }
  // Vidéos de présentation (gabarits/_video.html, 1er novembre 2026) : elles se lancent en
  // muet quand elles arrivent à l'écran (les navigateurs n'acceptent la lecture automatique
  // que sans le son) et se mettent en pause quand on les quitte. Rien n'est téléchargé avant
  // l'approche de la vidéo. Pas de lecture automatique si l'appareil demande moins
  // d'animations, ni si la personne a mis la vidéo en pause elle-même.
  var videos = document.querySelectorAll('video[data-auto]');
  var calme = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (videos.length && !calme && 'IntersectionObserver' in window) {
    var approche = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting) { e.target.preload = 'auto'; approche.unobserve(e.target); }
      });
    }, { rootMargin: '400px 0px' });
    var vue = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        var v = e.target;
        if (e.intersectionRatio >= 0.5) {
          if (v.paused && !v.dataset.pauseVoulue && !v.ended) {
            v.muted = true;
            v.dataset.auto = 'lecture';
            var p = v.play();
            if (p && p.catch) p.catch(function () {});
          }
        } else if (!v.paused) {
          v.dataset.auto = 'sortie';
          v.pause();
        }
      });
    }, { threshold: [0, 0.5] });
    videos.forEach(function (v) {
      v.addEventListener('pause', function () {
        // pause demandée par la personne (et non par la sortie de l'écran) : on ne relance plus
        if (v.dataset.auto === 'sortie') v.dataset.auto = '1'; else if (!v.ended) v.dataset.pauseVoulue = '1';
      });
      v.addEventListener('play', function () { delete v.dataset.pauseVoulue; });
      approche.observe(v);
      vue.observe(v);
    });
  }
  // Abonnement aux billets (liste maison, fonction Supabase « abonnement » : voir serveur-abonnement/)
  function appelAbonnement(api, donnees) {
    return fetch(api, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(donnees) })
      .then(function (r) { return r.json().catch(function () { return { etat: 'erreur' }; }); })
      .catch(function () { return { etat: 'reseau' }; });
  }
  var TEXTES_ABONNEMENT = {
    attente: 'Merci ! Un e-mail de confirmation vient de partir : cliquez sur son lien pour activer l\'abonnement (pensez à regarder dans les indésirables).',
    deja: 'Cette adresse est déjà abonnée : vous recevez déjà les nouveaux billets.',
    invalide: 'Cette adresse e-mail ne semble pas valide.',
    trop: 'Trop de demandes en ce moment : réessayez dans une heure.',
    reseau: 'La connexion a échoué. Vérifiez votre accès à Internet et réessayez.',
    erreur: 'L\'inscription n\'a pas pu aboutir. Réessayez un peu plus tard, ou écrivez-moi depuis la page Contact.',
    confirme: 'C\'est fait : votre abonnement est confirmé. Vous recevrez chaque nouveau billet par e-mail.',
    desabonne: 'C\'est fait : vous ne recevrez plus les billets par e-mail. Vous pouvez vous réabonner à tout moment.',
    inconnu: 'Ce lien n\'est pas (ou plus) valable. Si le problème continue, écrivez-moi depuis la page Contact.'
  };
  Array.prototype.forEach.call(document.querySelectorAll('form[data-abonnement]'), function (f) {
    var msg = f.parentNode.querySelector('[data-message-abonnement]'), bouton = f.querySelector('button');
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      var email = f.elements.email.value.trim();
      var dire = function (etat) { msg.textContent = TEXTES_ABONNEMENT[etat] || TEXTES_ABONNEMENT.erreur; msg.hidden = false; };
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) { dire('invalide'); f.elements.email.focus(); return; }
      bouton.disabled = true;
      appelAbonnement(f.getAttribute('data-api'), { action: 'inscrire', email: email, site: f.elements.site.value, source: f.getAttribute('data-source') })
        .then(function (r) { dire(r.etat); if (r.etat === 'attente' || r.etat === 'deja') f.reset(); bouton.disabled = false; });
    });
  });

  // Page /abonnement/ : liens des e-mails (?confirmer=… ou ?desinscrire=…)
  var pageAb = document.querySelector('[data-abonnement-page]');
  if (pageAb) {
    var apiAb = pageAb.getAttribute('data-api'), msgAb = pageAb.querySelector('[data-message-abonnement]');
    var direAb = function (etat) { msgAb.textContent = TEXTES_ABONNEMENT[etat] || TEXTES_ABONNEMENT.erreur; msgAb.hidden = false; };
    var jc = q.get('confirmer'), jd = q.get('desinscrire');
    if (jc) {
      msgAb.textContent = 'Confirmation en cours…'; msgAb.hidden = false;
      appelAbonnement(apiAb, { action: 'confirmer', jeton: jc }).then(function (r) { direAb(r.etat); });
    } else if (jd) {
      // un bouton plutôt qu'une désinscription immédiate : les antivirus des messageries ouvrent les liens tout seuls
      var bd = pageAb.querySelector('[data-desinscrire]');
      bd.hidden = false;
      bd.querySelector('button').addEventListener('click', function () {
        this.disabled = true;
        appelAbonnement(apiAb, { action: 'desinscrire', jeton: jd }).then(function (r) { bd.hidden = true; direAb(r.etat); });
      });
    }
  }

  // Vieux billets : certaines images venaient d'autres sites (aperçus Qwant, Giphy…) qui ne les servent plus.
  // Une image qui ne se charge pas est retirée, avec le lien ou la légende qui l'entoure, plutôt que
  // de laisser un cadre vide.
  var masquerImage = function (img) {
    var bloc = img;
    while (bloc.parentNode && !bloc.parentNode.classList.contains('article__corps') &&
           bloc.parentNode.textContent.trim() === (bloc.textContent || '').trim() &&
           bloc.parentNode.querySelectorAll('img').length === 1) { bloc = bloc.parentNode; }
    var leg = bloc.nextElementSibling;
    if (bloc.tagName === 'FIGURE' || !leg || leg.tagName !== 'FIGCAPTION') leg = null;
    bloc.style.display = 'none';
    if (leg) leg.style.display = 'none';
  };
  Array.prototype.forEach.call(document.querySelectorAll('.article__corps img'), function (img) {
    if (img.complete && img.naturalWidth === 0 && img.currentSrc !== '' ) { masquerImage(img); return; }
    img.addEventListener('error', function () { masquerImage(img); }, { once: true });
  });
})();
