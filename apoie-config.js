/* Cofre Aberto MS — interruptor da seção "Apoie" (campanha mensal no Apoia.se).
   apoie: false → o link "Apoie" fica escondido no menu do painel, no rodapé, no topo das páginas e na capa,
   e a página /apoie/ mostra "em breve" no lugar do botão da campanha.
   Para ligar (quando o Apoia.se aprovar a campanha): troque para true. Nada mais precisa mudar. */
window.APOIE = {
  apoie: false,                              // campanha "em revisão" no Apoia.se (02/12/2026); o dono avisa quando ligar
  link: "https://apoia.se/cofreabertoms",    // endereço da campanha (com "ms" no final)
};
(function () {
  var on = !!window.APOIE.apoie;
  var aplicar = function () {
    if (on) document.querySelectorAll(".btn-apoie").forEach(function (b) {
      b.style.display = b.dataset.d || (b.tagName === "A" && b.closest(".sidebar") ? "flex" : "");
    });
    document.querySelectorAll(".apoie-on").forEach(function (b) { b.style.display = on ? "" : "none"; });
    document.querySelectorAll(".apoie-off").forEach(function (b) { b.style.display = on ? "none" : ""; });
    document.querySelectorAll("a.apoie-link").forEach(function (a) { a.href = window.APOIE.link; });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", aplicar); else aplicar();
})();
