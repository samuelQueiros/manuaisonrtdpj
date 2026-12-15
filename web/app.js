"use strict";
// Interface do Gerador de Manuais. Sem dependências: DOM montado com h(), nunca com innerHTML.

const app = document.getElementById("app");
const OCUPADO = ["preparando", "gerando", "exportando"];
const NOMES = {
  preparando: "Preparando", gerando: "Gerando", exportando: "Exportando",
  revisao: "Aguardando revisão", concluido: "Concluído", falhou: "Falhou",
};
let temporizador = null;

function h(tag, attrs = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "style") Object.assign(el.style, v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const f of filhos.flat()) {
    if (f === null || f === undefined || f === false) continue;
    el.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return el;
}

async function api(caminho, opcoes = {}) {
  const r = await fetch(caminho, opcoes);
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try {
      const corpo = await r.json();
      if (typeof corpo.detail === "string") msg = corpo.detail;
      else if (Array.isArray(corpo.detail)) msg = "Dados inválidos: " + corpo.detail.map(d => d.msg).join("; ");
    } catch (_) { /* resposta sem JSON */ }
    throw new Error(msg);
  }
  return r.json();
}

function json(metodo, corpo) {
  return { method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) };
}

function relogio(s) {
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function selo(estado) {
  const e = estado.etapa;
  const classe = OCUPADO.includes(e) ? "ocupado" : e;
  return h("span", { class: `selo ${classe}` }, NOMES[e] || e);
}

function aviso(tipo, ...texto) {
  return h("div", { class: `alerta ${tipo}` }, ...texto);
}

// ---------------- rotas ----------------

function rotear() {
  clearTimeout(temporizador);
  const m = location.hash.match(/^#\/p\/([\w-]+)$/);
  if (m) telaProjeto(m[1]);
  else telaInicio();
}
window.addEventListener("hashchange", rotear);
rotear();

// ---------------- início ----------------

async function telaInicio() {
  app.replaceChildren(h("p", {}, h("span", { class: "giro" }), "Carregando..."));
  let projetos;
  try {
    projetos = await api("/api/projetos");
  } catch (e) {
    app.replaceChildren(aviso("erro", e.message));
    return;
  }

  const barra = h("div", { class: "barra oculto" }, h("div"));
  const msg = h("div");
  const form = h("form", {
    onsubmit: ev => { ev.preventDefault(); enviarVideo(form, barra, msg); },
  },
    h("div", { class: "linha-form" },
      h("div", {}, h("label", { for: "titulo" }, "Título do manual"),
        h("input", { type: "text", id: "titulo", name: "titulo", required: true, placeholder: "Manual de ..." })),
      h("div", {}, h("label", { for: "publico" }, "Público"),
        h("select", { id: "publico", name: "publico" },
          h("option", { value: "simples" }, "Usuários (linguagem simples)"),
          h("option", { value: "tecnico" }, "Interno (técnico)"))),
    ),
    h("label", { for: "video" }, "Vídeo do tutorial"),
    h("input", { type: "file", id: "video", name: "video", accept: "video/*", required: true }),
    h("div", { class: "acoes" }, h("button", { type: "submit" }, "Enviar e preparar")),
    barra, msg,
  );

  const linhas = projetos.map(p => h("tr", {},
    h("td", {}, h("a", { href: `#/p/${p.id}` }, p.titulo)),
    h("td", {}, selo(p.estado)),
    h("td", { class: "dica" }, p.id.slice(0, 8).replace(/(\d{4})(\d{2})(\d{2})/, "$3/$2/$1")),
  ));

  app.replaceChildren(
    h("h1", {}, "Manuais"),
    h("p", { class: "sub" }, "Envie um vídeo de tutorial, revise as telas e gere o manual em Word e PDF."),
    h("section", { class: "cartao" }, h("h2", {}, "Novo manual"), form),
    h("section", { class: "cartao" }, h("h2", {}, "Projetos"),
      projetos.length
        ? h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Título"), h("th", {}, "Situação"), h("th", {}, "Criado em"))),
            h("tbody", {}, linhas))
        : h("p", { class: "dica" }, "Nenhum projeto ainda.")),
  );
}

function enviarVideo(form, barra, msg) {
  const dados = new FormData(form);
  const botao = form.querySelector("button");
  botao.disabled = true;
  barra.classList.remove("oculto");
  msg.replaceChildren();
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/projetos");
  xhr.upload.onprogress = ev => {
    if (ev.lengthComputable) barra.firstChild.style.width = `${(ev.loaded / ev.total) * 100}%`;
  };
  xhr.onload = () => {
    botao.disabled = false;
    if (xhr.status === 200) {
      location.hash = `#/p/${JSON.parse(xhr.responseText).id}`;
    } else {
      let texto = `Erro ${xhr.status}`;
      try { texto = JSON.parse(xhr.responseText).detail || texto; } catch (_) { /* sem JSON */ }
      msg.replaceChildren(aviso("erro", texto));
      barra.classList.add("oculto");
    }
  };
  xhr.onerror = () => {
    botao.disabled = false;
    msg.replaceChildren(aviso("erro", "Falha de conexão durante o envio."));
  };
  xhr.send(dados);
}

// ---------------- projeto ----------------

async function telaProjeto(id) {
  let d;
  try {
    d = await api(`/api/projetos/${id}`);
  } catch (e) {
    app.replaceChildren(aviso("erro", e.message), h("a", { href: "#/" }, "Voltar"));
    return;
  }
  const titulo = d.projeto?.titulo || d.meta?.titulo || id;
  const partes = [
    h("p", {}, h("a", { href: "#/" }, "← Projetos")),
    h("h1", {}, titulo), h("p", { class: "sub" }, selo(d.estado)),
  ];

  if (d.estado.erro) partes.push(aviso("erro", d.estado.erro));

  if (OCUPADO.includes(d.estado.etapa)) {
    partes.push(h("section", { class: "cartao" },
      h("p", {}, h("span", { class: "giro" }), d.estado.mensagem || "Trabalhando..."),
      h("p", { class: "dica" },
        "Pode fechar esta página: o trabalho continua no servidor. A transcrição e a IA levam alguns minutos.")));
    app.replaceChildren(...partes);
    temporizador = setTimeout(() => telaProjeto(id), 2500);
    return;
  }

  if (d.projeto) {
    const editor = new Editor(id, d.projeto);
    partes.push(...editor.montar());
  }
  if (d.manual) partes.push(resultado(id, d));

  partes.push(h("div", { class: "acoes" },
    h("button", {
      class: "perigo", onclick: async () => {
        if (!confirm(`Excluir o projeto "${titulo}" com o vídeo, as telas e os arquivos gerados? Não dá para desfazer.`)) return;
        try { await api(`/api/projetos/${id}`, { method: "DELETE" }); location.hash = "#/"; }
        catch (e) { alert(e.message); }
      },
    }, "Excluir projeto")));
  app.replaceChildren(...partes);
}

function resultado(id, d) {
  const uso = d.uso || {};
  const custo = uso.custo_usd != null ? `US$ ${uso.custo_usd.toFixed(2)}` : "não calculado";
  const pontos = d.manual.pontos_a_confirmar || [];
  const subir = h("input", { type: "file", accept: ".json,application/json", class: "oculto" });
  subir.addEventListener("change", async () => {
    if (!subir.files.length) return;
    const fd = new FormData();
    fd.append("arquivo", subir.files[0]);
    try {
      await api(`/api/projetos/${id}/manual.json`, { method: "PUT", body: fd });
      await api(`/api/projetos/${id}/exportar`, { method: "POST" });
      telaProjeto(id);
    } catch (e) { alert(e.message); }
  });
  return h("section", { class: "cartao" },
    h("h2", {}, "Manual gerado"),
    h("p", { class: "dica" }, `Modelo: ${uso.modelo || "-"} · custo estimado: ${custo}`),
    pontos.length
      ? h("div", {}, aviso("aviso", h("strong", {}, "Pontos a confirmar antes de publicar "),
          "(só a equipe vê; não estão no documento):"),
          h("ul", { class: "pontos" }, pontos.map(p => h("li", {}, p))))
      : null,
    h("div", { class: "acoes" },
      d.arquivos.map(nome => h("a", {
        class: "botao", href: `/api/projetos/${id}/saida/${encodeURIComponent(nome)}`,
      }, `Baixar ${nome.endsWith(".pdf") ? "PDF" : "Word"}`))),
    h("div", { class: "acoes" },
      h("button", {
        class: "secundario", onclick: async () => {
          try { await api(`/api/projetos/${id}/exportar`, { method: "POST" }); telaProjeto(id); }
          catch (e) { alert(e.message); }
        },
      }, "Refazer Word e PDF"),
      h("a", { class: "botao secundario", href: `/api/projetos/${id}/manual.json` }, "Baixar manual.json"),
      h("button", { class: "secundario", onclick: () => subir.click() }, "Enviar manual.json editado"),
      subir),
  );
}

// ---------------- editor de revisão ----------------

class Editor {
  constructor(id, projeto) {
    this.id = id;
    this.p = structuredClone(projeto);
    this.modo = "tarja";
    this.quadros = [];
  }

  montar() {
    const p = this.p;
    this.campoTitulo = h("input", { type: "text", value: p.titulo });
    this.campoPublico = h("select", {},
      h("option", { value: "simples", selected: p.publico === "simples" }, "Usuários (linguagem simples)"),
      h("option", { value: "tecnico", selected: p.publico === "tecnico" }, "Interno (técnico)"));
    this.status = h("span", { class: "dica" });

    const modo = valor => h("label", {},
      h("input", {
        type: "radio", name: "modo", value: valor, checked: valor === this.modo,
        onchange: () => { this.modo = valor; },
      }), valor === "tarja" ? " Desenhar tarja" : " Desenhar recorte (vale para todas as telas)");

    const grade = h("div", { class: "grade" }, p.telas.map(t => this.cartaoTela(t)));

    const falas = p.transcricao.map(s => {
      const campo = h("textarea", { rows: Math.max(1, Math.ceil(s.texto.length / 90)) }, s.texto);
      campo.addEventListener("input", () => { s.texto = campo.value; });
      return h("div", { class: "fala" }, h("span", {}, relogio(s.inicio)), campo);
    });

    this.painelEnvio = h("div");
    const revisei = h("input", { type: "checkbox", id: "revisei" });
    const botaoGerar = h("button", { disabled: true, onclick: () => this.gerar() }, "Gerar manual com IA");
    revisei.addEventListener("change", () => { botaoGerar.disabled = !revisei.checked; });

    return [
      aviso("info", "Antes de gerar: confira cada tela, desmarque as que não devem ir para a IA e cubra ",
        "com tarjas nomes, CPFs, e-mails e outros dados pessoais. Só sai do servidor o que aparece em ",
        h("strong", {}, "Conferir o que será enviado"), "."),
      h("section", { class: "cartao" },
        h("h2", {}, "1. Dados do manual"),
        h("div", { class: "linha-form" },
          h("div", {}, h("label", {}, "Título"), this.campoTitulo),
          h("div", {}, h("label", {}, "Público"), this.campoPublico))),
      h("section", { class: "cartao" },
        h("h2", {}, `2. Telas (${p.telas.length})`),
        h("div", { class: "ferramentas" }, modo("tarja"), modo("recorte"),
          h("button", { class: "secundario", onclick: () => { p.recorte = null; this.redesenhar(); } }, "Remover recorte")),
        h("p", { class: "dica" },
          "Arraste sobre a imagem para desenhar. Clique numa tarja para apagá-la. O recorte tira, por exemplo, ",
          "as barras do navegador e do Windows."),
        grade),
      h("section", { class: "cartao" },
        h("h2", {}, "3. Transcrição"),
        p.transcricao.length ? falas : h("p", { class: "dica" }, "O vídeo não tem fala."),
        h("p", { class: "dica" }, "CPFs, CNPJs, e-mails e telefones são mascarados automaticamente no envio.")),
      h("section", { class: "cartao" },
        h("h2", {}, "4. Conferir e gerar"),
        h("div", { class: "acoes" },
          h("button", { class: "secundario", onclick: () => this.salvar() }, "Salvar alterações"),
          h("button", { class: "secundario", onclick: () => this.conferir() }, "Conferir o que será enviado"),
          this.status),
        this.painelEnvio,
        h("div", { class: "acoes" },
          h("label", { style: { fontWeight: 400 } }, revisei,
            " Revisei as telas e a transcrição; não há dados pessoais visíveis."),
        ),
        h("div", { class: "acoes" }, botaoGerar)),
    ];
  }

  cartaoTela(t) {
    const img = h("img", { src: `/api/projetos/${this.id}/telas/${t.arquivo}`, alt: `Tela ${t.n}`, loading: "lazy" });
    const quadro = h("div", { class: "quadro" }, img);
    const cartao = h("div", { class: `tela${t.usar ? "" : " fora"}` });
    const usar = h("input", { type: "checkbox", checked: t.usar });
    usar.addEventListener("change", () => { t.usar = usar.checked; cartao.classList.toggle("fora", !t.usar); });
    cartao.append(
      h("div", { class: "tela-cab" }, h("strong", {}, `Tela ${t.n} · ${relogio(t.tempo)}`),
        h("label", {}, usar, " usar")),
      quadro);
    this.quadros.push({ t, quadro });
    this.desenharQuadro(t, quadro);
    this.ativarDesenho(t, quadro);
    return cartao;
  }

  redesenhar() {
    for (const { t, quadro } of this.quadros) this.desenharQuadro(t, quadro);
  }

  desenharQuadro(t, quadro) {
    quadro.querySelectorAll(".tarja, .recorte").forEach(el => el.remove());
    const pos = ([x, y, w, hh]) => ({ left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${hh * 100}%` });
    t.tarjas.forEach((r, i) => {
      const el = h("div", { class: "tarja", title: "Clique para apagar", style: pos(r) });
      el.addEventListener("pointerdown", ev => ev.stopPropagation());
      el.addEventListener("click", () => { t.tarjas.splice(i, 1); this.desenharQuadro(t, quadro); });
      quadro.append(el);
    });
    if (this.p.recorte) quadro.append(h("div", { class: "recorte", style: pos(this.p.recorte) }));
  }

  ativarDesenho(t, quadro) {
    let inicio = null, fantasma = null;
    const ponto = ev => {
      const r = quadro.getBoundingClientRect();
      return [Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)),
              Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height))];
    };
    const retangulo = (a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])];
    quadro.addEventListener("pointerdown", ev => {
      if (ev.button !== 0) return;
      quadro.setPointerCapture(ev.pointerId);
      inicio = ponto(ev);
      fantasma = h("div", { class: this.modo === "tarja" ? "tarja nova" : "recorte" });
      quadro.append(fantasma);
    });
    quadro.addEventListener("pointermove", ev => {
      if (!inicio) return;
      const [x, y, w, hh] = retangulo(inicio, ponto(ev));
      Object.assign(fantasma.style, { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${hh * 100}%` });
    });
    const fim = ev => {
      if (!inicio) return;
      const r = retangulo(inicio, ponto(ev)).map(v => Math.round(v * 10000) / 10000);
      inicio = null;
      fantasma.remove();
      if (r[2] < 0.01 || r[3] < 0.01) return;  // clique sem arrastar
      if (this.modo === "tarja") { t.tarjas.push(r); this.desenharQuadro(t, quadro); }
      else { this.p.recorte = r; this.redesenhar(); }
    };
    quadro.addEventListener("pointerup", fim);
    quadro.addEventListener("pointercancel", () => { inicio = null; fantasma?.remove(); });
  }

  revisao() {
    const ret = r => r && { x: r[0], y: r[1], w: r[2], h: r[3] };
    return {
      titulo: this.campoTitulo.value,
      publico: this.campoPublico.value,
      recorte: ret(this.p.recorte),
      telas: this.p.telas.map(t => ({ n: t.n, usar: t.usar, tarjas: t.tarjas.map(ret) })),
      transcricao: this.p.transcricao,
    };
  }

  async salvar(silencioso = false) {
    this.status.textContent = "Salvando...";
    try {
      await api(`/api/projetos/${this.id}`, json("PUT", this.revisao()));
      this.status.textContent = silencioso ? "" : "Alterações salvas.";
      return true;
    } catch (e) {
      this.status.textContent = "";
      alert(e.message);
      return false;
    }
  }

  async conferir() {
    if (!(await this.salvar(true))) return;
    try {
      const r = await api(`/api/projetos/${this.id}/conferir`, { method: "POST" });
      const marca = `?v=${Date.now()}`;
      this.painelEnvio.replaceChildren(
        aviso("info", `${r.telas.length} telas e a transcrição abaixo sairão do servidor para a IA. Nada foi enviado ainda.`),
        h("div", { class: "grade envio-grade" },
          r.telas.map(a => h("img", { src: `/api/projetos/${this.id}/envio/${a}${marca}`, alt: a, loading: "lazy" }))),
        r.transcricao.length
          ? h("details", { style: { marginTop: "12px" } }, h("summary", {}, "Transcrição que será enviada"),
              r.transcricao.map(s => h("p", {}, h("span", { class: "dica" }, `[${relogio(s.inicio)}] `), s.texto)))
          : null);
    } catch (e) { alert(e.message); }
  }

  async gerar() {
    if (!(await this.salvar(true))) return;
    try {
      await api(`/api/projetos/${this.id}/gerar`, json("POST", { revisei_as_telas: true }));
      telaProjeto(this.id);
    } catch (e) { alert(e.message); }
  }
}
