// Site do Ipê: os clipes só carregam e tocam quando aparecem na tela (sem som, em laço); quem prefere menos
// movimento vê o pôster e toca no botão. E uma sugestão discreta de idioma, pela língua do navegador.
(function () {
  "use strict";
  var menosMovimento = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function carregar(v) {
    if (!v.getAttribute("src") && v.dataset.src) { v.src = v.dataset.src; }
  }
  function marcar(v, tocando) {
    var b = v.parentNode.querySelector(".clipe-botao");
    if (!b) return;
    b.classList.toggle("parado", !tocando);
    b.setAttribute("aria-label", tocando ? b.dataset.pausar : b.dataset.tocar);
  }
  function tocar(v) {
    carregar(v);
    var p = v.play();
    if (p && p.catch) p.catch(function () { marcar(v, false); });
    marcar(v, true);
  }
  function pausar(v) { v.pause(); marcar(v, false); }

  var videos = Array.prototype.slice.call(document.querySelectorAll(".clipe video"));
  videos.forEach(function (v) {
    marcar(v, false);
    var b = v.parentNode.querySelector(".clipe-botao");
    if (b) b.addEventListener("click", function (ev) {
      ev.preventDefault(); ev.stopPropagation();
      v.dataset.manual = "1";
      if (v.paused) tocar(v); else pausar(v);
    });
  });
  if ("IntersectionObserver" in window) {
    var obs = new IntersectionObserver(function (ents) {
      ents.forEach(function (en) {
        var v = en.target;
        if (en.isIntersecting) {
          if (!menosMovimento && !v.dataset.manual) tocar(v);
        } else if (!v.paused) { pausar(v); }
      });
    }, { threshold: 0.35 });
    videos.forEach(function (v) { obs.observe(v); });
  }

  // sugestão de idioma (uma vez; a escolha fica neste navegador)
  try {
    var atual = document.body.dataset.lingua;
    var nav = (navigator.language || "en").toLowerCase().slice(0, 2);
    var mapa = window.IPE_LINGUAS || {};
    var visto = localStorage.getItem("ipe-site-lingua");
    if (!visto && nav !== atual && mapa[nav]) {
      var caixa = document.getElementById("sugestao");
      var d = mapa[nav];
      caixa.innerHTML = '<div class="largura"><span lang="' + nav + '">' + d.texto + '</span><a lang="' + nav +
        '" href="' + d.url + '">' + d.ir + '</a><button type="button" aria-label="×">×</button></div>';
      caixa.hidden = false;
      caixa.querySelector("button").addEventListener("click", function () {
        caixa.hidden = true;
        try { localStorage.setItem("ipe-site-lingua", atual); } catch (e) { /* sem armazenamento */ }
      });
      caixa.querySelector("a").addEventListener("click", function () {
        try { localStorage.setItem("ipe-site-lingua", nav); } catch (e) { /* sem armazenamento */ }
      });
    }
    document.querySelectorAll(".linguas a").forEach(function (a) {
      a.addEventListener("click", function () {
        try { localStorage.setItem("ipe-site-lingua", a.getAttribute("lang")); } catch (e) { /* idem */ }
      });
    });
  } catch (e) { /* sem armazenamento: sem sugestão */ }
})();

// Página de download: acha a última versão pela API do GitHub e põe o link direto de cada arquivo (se falhar,
// os botões continuam levando à página do release). Destaca o sistema de quem está vendo.
(function () {
  "use strict";
  var cartoes = document.querySelectorAll(".so");
  if (!cartoes.length) return;
  var ua = (navigator.userAgent || "") + " " + (navigator.platform || "");
  var so = /Android|iPhone|iPad|iPod/i.test(ua) ? "" : /Win/i.test(ua) ? "windows" : /Mac/i.test(ua) ? "macos" :
    /Linux|X11|CrOS/i.test(ua) ? "linux" : "";
  Array.prototype.forEach.call(cartoes, function (c) {
    if (c.dataset.so === so) {
      c.classList.add("sugerido");
      c.querySelector(".so-sugerido").hidden = false;
      c.parentNode.insertBefore(c, c.parentNode.firstChild);
    }
  });
  function mb(n) { return (n / 1048576).toFixed(0) + " MB"; }
  try {
    fetch("https://api.github.com/repos/filipebarra/ipe/releases/latest", { headers: { Accept: "application/vnd.github+json" } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (rel) {
        var v = document.querySelector("[data-versao]");
        if (v) v.textContent = (rel.tag_name || "").replace(/^v/, "");
        Array.prototype.forEach.call(document.querySelectorAll("[data-sufixo]"), function (a) {
          (rel.assets || []).forEach(function (x) {
            if (x.name.slice(-a.dataset.sufixo.length) === a.dataset.sufixo) {
              a.href = x.browser_download_url;
              var t = a.querySelector("[data-tam]"); if (t) t.textContent = mb(x.size);
            }
          });
        });
      })
      .catch(function () { var v = document.querySelector("[data-versao]"); if (v) v.textContent = "—"; });
  } catch (e) { /* sem fetch: fica o link do release */ }
})();
