/* Selo do ICP por base — mudança só de EXIBIÇÃO aprovada pelo dono em 27/12/2026 (a regra e o cálculo não mudam).
   Preenche cada <p data-selo-base="..."> com o selo da base lido de /dados/icp_resumo.json (refeito a cada conferência,
   por isso a página não precisa ser regravada quando a data muda). Sem número: a nota fica só em Sobre → Confiabilidade.
   verde "Conferido na fonte" · cinza "Conferência parcial" · vermelho "Divergência com a fonte". */
(function () {
  var alvos = document.querySelectorAll("[data-selo-base]");
  if (!alvos.length || !window.fetch) return;
  var COR = { conferido: "#22c55e", parcial: "#9aa0a6", divergencia: "#ef4444" };
  var SIMB = { conferido: "\u2713", parcial: "?", divergencia: "\u26A0" };
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function br(d) { return d && d.length >= 10 ? d.slice(8, 10) + "/" + d.slice(5, 7) + "/" + d.slice(0, 4) : "sem conferência registrada"; }
  fetch("/dados/icp_resumo.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
    var bases = (d && d.bases) || {};
    alvos.forEach(function (el) {
      var id = el.getAttribute("data-selo-base"), b = bases[id], s = b && b.selo;
      if (!s || !COR[s.tipo]) return;
      var dica = (el.getAttribute("data-selo-nome") || id) + ": " + s.motivo + " · última conferência: " + br(s.data) + " · detalhes em Sobre → Confiabilidade";
      el.innerHTML = '<a class="selo-icp selo-' + s.tipo + '" data-selo="' + s.tipo + '" href="/confiabilidade/' + encodeURIComponent(id) + '/" title="' + esc(dica) +
        '" style="display:inline-flex;align-items:center;gap:5px;font-size:.78rem;font-weight:600;color:' + COR[s.tipo] + ';border:1px solid ' + COR[s.tipo] +
        ';border-radius:999px;padding:2px 9px;text-decoration:none"><span aria-hidden="true">' + SIMB[s.tipo] + "</span>" + esc(s.rotulo) + "</a>";
      el.hidden = false;
    });
  }).catch(function () {});
})();
