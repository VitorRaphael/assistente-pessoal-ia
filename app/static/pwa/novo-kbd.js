"use strict";
// Teclado próprio do app novo (tema claro azul-gelo, vidro e azul JARVIS). Substitui o teclado do sistema: o campo é só um <div>,
// então o Android nunca abre o dele. QWERTY pt-BR com ç, acentos por tecla morta (´ ` ^ ~ ¨ + vogal), 123/símbolos, caps (toque duplo no ⇧).
// Uso: const k = JarvisKbd.mount({ root, field, onEnter(text), onClose(), onChange(text) }); k.show(); k.hide(); k.clear(); k.value
const JarvisKbd = (() => {
  const LETTERS = ["qwertyuiop", "asdfghjklç", "zxcvbnm"];
  const SYMS = ["1234567890", "-/:;()R$&@", ".,?!'\"%+="];
  const DEAD = { "´": "́", "`": "̀", "^": "̂", "~": "̃", "¨": "̈" };
  const ICON = {
    back: '<svg viewBox="0 0 24 24"><path d="M21 5H9l-6 7 6 7h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1zM15.5 14.6 13.4 12.5l-2.1 2.1-1.4-1.4 2.1-2.1-2.1-2.1 1.4-1.4 2.1 2.1 2.1-2.1 1.4 1.4-2.1 2.1 2.1 2.1z"/></svg>',
    shift: '<svg viewBox="0 0 24 24"><path d="M12 3 3 13h5v7h8v-7h5z"/></svg>',
    send: '<svg viewBox="0 0 24 24"><path d="M4 12l16-8-6 16-3-7z"/></svg>',
    down: '<svg viewBox="0 0 24 24"><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };

  function mount({ root, field, onEnter, onClose, onChange, placeholder = "Escreva ao Jarvis", enterIcon = "send" }) {
    let text = "", layer = "abc", shift = false, caps = false, dead = "", accents = false, lastShift = 0;
    const txt = document.createElement("span"), caret = document.createElement("i"), ph = document.createElement("span");
    ph.className = "kph"; ph.textContent = placeholder; caret.className = "kcaret";
    field.replaceChildren(ph, txt, caret);

    function paint() {
      txt.textContent = text;
      ph.hidden = !!text;
      field.scrollLeft = field.scrollWidth;
      if (onChange) onChange(text);
    }
    function put(ch) {
      if (dead) {   // tecla morta pendente: ´ + a = á ; ´ + x vira "´x"
        const combined = (ch + DEAD[dead]).normalize("NFC");
        text += combined.length === 1 ? combined : dead + ch; dead = "";
      } else text += ch;
      if (shift && !caps) shift = false;
      paint(); draw();
    }
    function back() { if (dead) dead = ""; else text = Array.from(text).slice(0, -1).join(""); paint(); draw(); }
    function enter() { const t = text.trim(); if (!t) return; if (onEnter) onEnter(t); }

    function key(label, cls, action, html) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "k " + (cls || ""); if (html) b.innerHTML = html; else b.textContent = label;
      b.setAttribute("aria-label", cls && cls.includes("back") ? "Apagar" : cls && cls.includes("enter") ? "Enviar" : cls && cls.includes("shift") ? "Maiúscula" : label);
      // pointerdown: responde na hora (sem o atraso de 300 ms do toque) e não rouba o foco de nada
      b.addEventListener("pointerdown", (e) => { e.preventDefault(); b.classList.add("down"); action(); if (navigator.vibrate) try { navigator.vibrate(8); } catch (_) {} });
      const up = () => b.classList.remove("down");
      b.addEventListener("pointerup", up); b.addEventListener("pointerleave", up); b.addEventListener("pointercancel", up);
      return b;
    }
    function row(...items) { const r = document.createElement("div"); r.className = "krow"; r.append(...items); return r; }
    const upper = () => shift || caps;

    function draw() {
      const rows = [];
      if (accents && layer === "abc") {
        rows.push(row(...Object.keys(DEAD).map((d) => key(d, "dead" + (dead === d ? " on" : ""), () => { dead = dead === d ? "" : d; draw(); })),
          key("ç", "dead", () => put(upper() ? "Ç" : "ç"))));
      }
      if (layer === "abc") {
        for (let i = 0; i < 3; i++) {
          const keys = Array.from(LETTERS[i]).map((c) => key(upper() ? c.toUpperCase() : c, "", () => put(upper() ? c.toUpperCase() : c)));
          if (i === 2) {
            const sh = key("", "wide shift" + (caps ? " caps" : shift ? " on" : ""), () => {
              const now = Date.now();
              if (now - lastShift < 380) { caps = !caps; shift = caps; } else { shift = !shift; if (!shift) caps = false; }
              lastShift = now; draw();
            }, ICON.shift);
            rows.push(row(sh, ...keys, key("", "wide back", back, ICON.back)));
          } else rows.push(row(...keys));
        }
      } else {
        for (let i = 0; i < 3; i++) {
          const keys = Array.from(SYMS[i]).map((c) => key(c, "", () => put(c)));
          rows.push(row(...(i === 2 ? [...keys, key("", "wide back", back, ICON.back)] : keys)));
        }
      }
      rows.push(row(
        key("", "fn close", () => onClose && onClose(), ICON.down),
        key(layer === "abc" ? "123" : "ABC", "fn", () => { layer = layer === "abc" ? "sym" : "abc"; draw(); }),
        key("´^", "fn" + (accents ? " on" : ""), () => { accents = !accents; if (!accents) dead = ""; layer = "abc"; draw(); }),
        key("espaço", "space", () => put(" ")),
        key(",", "fn", () => put(",")),
        key(".", "fn", () => put(".")),
        key("", "fn enter", enter, ICON[enterIcon]),
      ));
      root.replaceChildren(...rows);
    }
    draw(); paint();
    return {
      get value() { return text; },
      clear() { text = ""; dead = ""; shift = false; caps = false; paint(); draw(); },
      show() { root.hidden = false; field.classList.add("live"); },
      hide() { root.hidden = true; field.classList.remove("live"); },
    };
  }
  return { mount };
})();
