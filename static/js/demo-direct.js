/* Démo « vote et commentaires en direct » de la page Intervention à distance.
   Joue une petite séquence en boucle (vote sur téléphone → l'écran projeté reçoit,
   puis les commentaires arrivent). Les questions et les commentaires sont réels :
   voir contenu/interventions/a-distance.md. S'arrête hors de l'écran ; immobile
   (état final) si l'utilisateur a demandé moins d'animations. */
(function () {
  var demos = document.querySelectorAll('[data-demo-direct]');
  if (!demos.length) return;
  var calme = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  demos.forEach(function (demo) {
    var etapes = [
      ['s1', 1400],         // la question est projetée et arrive sur le téléphone
      ['s1 tap', 900],      // le doigt touche « Complot réel »
      ['s1 tap envoye', 700],
      ['s1 envoye recu', 2600], // l'écran projeté reçoit le vote
      ['s2', 900],          // on passe aux commentaires
      ['s2 c1', 1700],
      ['s2 c1 c2', 1700],
      ['s2 c1 c2 c3', 1700],
      ['s2 c1 c2 c3 c4', 3600],
      ['', 500]           // court fondu avant de recommencer
    ];
    if (calme) { demo.className += ' s2 c1 c2 c3 c4 fixe'; return; }
    var base = demo.className, i = 0, minuteur = null, visible = false;
    function suivante() {
      var e = etapes[i];
      demo.className = base + ' ' + e[0];
      i = (i + 1) % etapes.length;
      minuteur = setTimeout(function () { if (visible) suivante(); else minuteur = null; }, e[1]);
    }
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entrees) {
        visible = entrees[0].isIntersecting;
        if (visible && !minuteur) suivante();
      }, { threshold: 0.25 }).observe(demo);
    } else { visible = true; suivante(); }
  });
})();
