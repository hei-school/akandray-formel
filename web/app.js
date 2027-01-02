// Akandray — application web légère (aucune dépendance, ~15 Kio).
// Sécurité : aucune donnée n'est insérée comme HTML (pas d'innerHTML) ; le
// jeton est gardé en sessionStorage (perdu à la fermeture de l'onglet).
// Transparence : le navigateur RECALCULE lui-même la chaîne d'empreintes (F13),
// les frais (F3), la cagnotte (F2) et le tirage (F8) ; il ne croit pas le serveur.
"use strict";
const API = window.AKANDRAY_API;
let langue = localStorage.getItem("langue") || "mg";
const jma = (x) => String(x).replace(/^(\d{4})-(\d\d)-(\d\d)$/, "$3/$2/$1");
const remplir = (texte, v) => texte.replace(/\{(\w+)\}/g, (_, k) => (v && v[k] != null ? jma(v[k]) : "?"));
const t = (k, v) => remplir((T[langue] && T[langue][k]) || T.fr[k] || k, Object.assign({}, AKANDRAY_LIMITES, v));
const rythme = (d) => (d === "mois" ? t("chaque_mois") : t("chaque_n_jours", { n: d }));
// Dates possibles pour la première échéance (même calcul que le serveur, qui décide).
function datesPossibles(duree, maintenant) {
  const d = new Date(maintenant + 3 * 3600e3);      // date à Madagascar (UTC+3)
  const tot = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + AKANDRAY_LIMITES.min_jours));
  const [a, m, j] = [tot.getUTCFullYear(), tot.getUTCMonth(), tot.getUTCDate()];
  const tard = duree === "mois" ? Date.UTC(a, m + 1, Math.min(j, new Date(Date.UTC(a, m + 2, 0)).getUTCDate()))
    : Date.UTC(a, m, j + Number(duree));
  return [tot, new Date(tard)].map((x) => x.toISOString().slice(0, 10));
}
// Raison d'un échec, en clair ; un code inconnu reste affiché pour pouvoir être signalé.
const raison = (e) => remplir((ERREURS[langue] || ERREURS.fr)[e.code] || t("erreur") + (e.code ? " (" + e.code + ")" : ""), e.details);
const $app = document.getElementById("app");

function h(tag, attrs, ...enfants) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of enfants.flat()) if (c != null) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}
const ar = (n) => new Intl.NumberFormat(langue === "fr" ? "fr-FR" : "fr-FR").format(n) + " Ar";
function afficher(...noeuds) { $app.replaceChildren(...noeuds.flat(Infinity).filter((n) => n != null)); window.scrollTo(0, 0); }
function message(texte, classe) { return h("p", { class: "message " + (classe || "") }, texte); }

async function appel(methode, chemin, corps) {
  const r = await fetch(API + chemin, {
    method: methode,
    headers: Object.assign({ "Content-Type": "application/json" },
      sessionStorage.jeton ? { Authorization: "Bearer " + sessionStorage.jeton } : {}),
    body: corps ? JSON.stringify(corps) : undefined,
  }).catch(() => { throw Object.assign(new Error("reseau"), { code: "reseau" }); });
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && chemin !== "/connexion") { delete sessionStorage.jeton; location.hash = "#/connexion"; }
  if (!r.ok) throw Object.assign(new Error(d.erreur || "erreur"), { code: d.erreur || (r.status >= 500 ? "erreur_interne" : "http_" + r.status), statut: r.status, details: d });
  return d;
}
async function sha256hex(texte) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texte));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}
function champ(nom, cle, type, extra) {
  return [h("label", { for: nom }, t(cle)), h(type === "textarea" ? "textarea" : "input",
    Object.assign({ id: nom, name: nom, type: type || "text", required: true }, extra || {}))];
}
function formulaire(enfants, action) {
  const f = h("form", {}, ...enfants);
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const b = f.querySelector("button[type=submit]"); b.disabled = true;
    f.querySelectorAll(".message").forEach((m) => m.remove());   // l'erreur de l'essai précédent
    try { await action(Object.fromEntries(new FormData(f))); }
    catch (e) { f.append(message(raison(e), "alerte")); }
    finally { b.disabled = false; }
  });
  return f;
}

// Bouton qui appelle l'API : en cas de refus, la raison s'affiche juste en dessous.
function bouton(cle, action, classe) {
  const b = h("button", { class: classe, type: "button" }, t(cle));
  b.addEventListener("click", async () => {
    if (b.nextSibling && b.nextSibling.className === "message alerte") b.nextSibling.remove();
    b.disabled = true;
    try { await action(); }
    catch (e) { b.after(message(raison(e), "alerte")); }
    finally { b.disabled = false; }
  });
  return b;
}

// Ligne de liste lisible sur un petit écran (à la place d'un tableau à plusieurs colonnes).
const rangee = (gauche, droite, sous, ...suite) => h("div", { class: "rangee" },
  h("div", { class: "haut" }, h("span", {}, gauche), h("span", {}, droite)), sous ? h("div", { class: "doux" }, sous) : null, ...suite);

// --------------------------------------------------------------------- vues
const vues = {
  async connexion() {
    afficher(h("h1", {}, t("connexion")), formulaire([
      ...champ("identifiant", "identifiant", "text", { autocomplete: "username", autocapitalize: "none", spellcheck: "false" }),
      ...champ("mdp", "mdp", "password", { autocomplete: "current-password" }),
      h("p", {}, h("button", { type: "submit" }, t("connexion")))], async (d) => {
        const r = await appel("POST", "/connexion", { identifiant: d.identifiant, mot_de_passe: d.mdp });
        sessionStorage.jeton = r.jeton; location.hash = "#/";
      }), h("p", {}, t("pas_de_compte"), " ", h("a", { href: "#/inscription" }, t("inscription"))));
  },
  async inscription() {
    afficher(h("h1", {}, t("inscription")), formulaire([
      ...champ("nom", "nom", "text", { autocomplete: "name" }), ...champ("email", "email", "email", { autocomplete: "email" }),
      ...champ("telephone", "telephone", "tel", { placeholder: "032 12 345 67", autocomplete: "tel" }),
      ...champ("mdp", "mdp", "password", { minlength: 10, autocomplete: "new-password" }),
      h("label", { for: "langue_pref" }, t("langue_pref")),
      h("select", { id: "langue_pref", name: "langue" }, h("option", { value: "mg" }, "Malagasy"), h("option", { value: "fr" }, "Français")),
      h("p", {}, h("button", { type: "submit" }, t("inscription")))], async (d) => {
        await appel("POST", "/inscription", { nom: d.nom, email: d.email, telephone: d.telephone, mot_de_passe: d.mdp, langue: d.langue });
        location.hash = "#/connexion";
      }), h("p", {}, t("deja_compte"), " ", h("a", { href: "#/connexion" }, t("connexion"))));
  },
  async accueil() {
    const d = await appel("GET", "/moi");
    const tontines = d.tontines.length ? d.tontines.map((x) => h("div", { class: "carte" },
      h("a", { href: "#/tontine/" + x.id }, h("strong", {}, x.nom)), " ",
      h("span", { class: "etiquette" }, t("statut_" + x.statut)), x.president ? h("span", { class: "doux" }, " · " + t("president")) : null,
      h("div", { class: "doux" }, `${x.membres}/${x.nb_membres} ${t("membres").toLowerCase()}`))) : [h("p", { class: "doux" }, t("aucune"))];
    const invitations = d.invitations.map((i) => h("div", { class: "carte" },
      h("strong", {}, i.tontine), h("div", { class: "doux" }, `${ar(i.montant_min)} · ${rythme(i.duree_echeance)} · ${i.nb_membres} ${t("membres").toLowerCase()} · ${i.places_restantes} ${t("places")}`),
      i.ma_reponse === null ? h("div", { class: "ligne" },
        bouton("accepter", () => repondre(i.invitation_id, true)),
        bouton("refuser", () => repondre(i.invitation_id, false), "second"))
        : h("p", { class: "doux" }, i.ma_reponse ? "✓ " + t("accepter") : t("refuser"))));
    const admettre = d.a_admettre.map((a) => h("div", { class: "carte ligne" }, h("span", {}, `${a.nom} → ${a.tontine}`),
      bouton("admettre", async () => { await appel("POST", `/invitations/${a.invitation_id}/admission`); router(); })));
    afficher(h("h1", {}, d.moi.nom),
      admettre.length ? [h("h2", {}, t("a_admettre")), ...admettre] : [],
      invitations.length ? [h("h2", {}, t("invitations")), ...invitations] : [],
      h("h2", {}, t("mes_tontines")), ...tontines,
      h("p", {}, h("a", { class: "bouton", href: "#/creer" }, t("creer"))), h("p", { class: "ligne" }, h("a", { href: "#/flux" }, t("flux")), h("a", { href: "#/admin" }, t("admin"))));
  },
  async creer() {
    const choix = h("select", { id: "duree", name: "duree" }, h("option", { value: "mois" }, rythme("mois")),
      Array.from({ length: 28 }, (_, i) => h("option", { value: i + 3 }, rythme(i + 3))));
    const premiere = champ("premiere", "premiere", "date"), aide = h("p", { class: "doux" });
    const ajuster = () => {
      const [tot, tard] = datesPossibles(choix.value, Date.now());
      premiere[1].min = tot; premiere[1].max = tard;
      aide.textContent = t("premiere_aide", { tot, tard });
    };
    choix.addEventListener("change", ajuster); ajuster();
    afficher(h("h1", {}, t("creer")), message(t("definitif")), formulaire([
      ...champ("nom", "nom_tontine", "text", { maxlength: 60 }),
      ...champ("montant_min", "montant_min", "number", { min: 100, step: 100, inputmode: "numeric" }),
      h("label", { for: "duree" }, t("duree")), choix, ...premiere, aide,
      ...champ("nb", "nb_membres", "number", { min: AKANDRAY_LIMITES.min_membres, max: AKANDRAY_LIMITES.max_membres, inputmode: "numeric", value: AKANDRAY_LIMITES.min_membres }),
      ...champ("invites", "invites", "textarea", { rows: 6, autocapitalize: "none", spellcheck: "false" }),
      h("p", {}, h("button", { type: "submit" }, t("creer")))], async (d) => {
        const r = await appel("POST", "/tontines", { nom: d.nom, montant_min: parseInt(d.montant_min, 10), premiere_echeance: d.premiere,
          duree_echeance: d.duree === "mois" ? "mois" : Number(d.duree),
          nb_membres: parseInt(d.nb, 10), invites: d.invites.split(/\n+/).map((x) => x.trim()).filter(Boolean) });
        location.hash = "#/tontine/" + r.id;
      }));
  },
  async tontine(id) {
    const v = await appel("GET", "/tontines/" + id);
    const verif = h("div", {});
    const mes = v.mes_paiements.map((p) => rangee(h("code", {}, p.reference), t(p.statut)));
    const retards = v.mes_retards.map((r) => message(`${t("retard")} ${r.tour} : ${ar(r.manque)} ${t("manque")}.`));
    // F2/F3 recalculés dans le navigateur, à partir des cotisations visibles
    const controle = (x) => {
      const brut = v.cotisations.filter((c) => c.tour === x.tour).reduce((s, c) => s + c.montant, 0);
      const frais = Math.floor((brut * v.nb_membres) / 100);
      return brut === x.brut && frais === x.frais && x.net === brut - frais;
    };
    afficher(h("h1", {}, v.nom), h("p", {}, h("span", { class: "etiquette" }, t("statut_" + v.statut)), " ",
      h("span", { class: "doux" }, `${ar(v.montant_min)} · ${rythme(v.duree_echeance)} · ${t("frais")} ${v.frais_pourcentage} % · ${t("president")} : ${v.president}`)),
      retards,
      v.statut === "active" ? [h("h2", {}, t("declarer")), formulaire([...champ("reference", "reference", "text", { autocapitalize: "characters", autocomplete: "off", spellcheck: "false" }),
        h("p", {}, h("button", { type: "submit" }, t("envoyer")))], async (d) => {
          await appel("POST", `/tontines/${id}/cotisations`, { reference: d.reference }); router();
        })] : [],
      mes.length ? [h("h2", {}, t("mes_paiements")), mes] : [],
      h("h2", {}, t("cagnotte")), h("p", {}, h("strong", {}, ar(v.cagnotte_en_cours))),
      h("h2", {}, t("membres")), h("ol", {}, v.membres.map((m) => h("li", {}, m.nom))),
      h("h2", {}, t("ordre_tours")), v.tirages.length ? null : h("p", { class: "doux" }, t("ordre_attente")),
      v.echeances.map((d, i) => rangee(`${i + 1}. ${v.tirages[i] ? v.tirages[i].beneficiaire : "—"}`, jma(d))),
      h("h2", {}, t("versements")), v.versements.length ? v.versements.map((x) => rangee(`${x.tour}. ${x.beneficiaire}`,
        h("span", {}, ar(x.net), " ", controle(x) ? h("span", { class: "ok", title: "brut = Σ cotisations, frais = ⌊brut·N/100⌋" }, "✓") : h("span", { class: "alerte" }, "✗")),
        `${t("brut")} : ${ar(x.brut)} · ${t("frais")} : ${ar(x.frais)}`,
        x.pour_moi && x.reference_orange && !x.confirme ? bouton("confirmer_reception", async () => { await appel("POST", `/tontines/${id}/versements/${x.tour}/confirmation`); router(); }) : null)) : h("p", { class: "doux" }, t("aucune")),
      h("h2", {}, t("cotisations")), v.cotisations.length ? v.cotisations.map((c) => rangee(c.membre, ar(c.montant), `${jma(c.date)} · ${t("tour")} ${c.tour}`)) : h("p", { class: "doux" }, t("aucune")),
      h("h2", {}, t("verifier")), h("p", { class: "doux" }, h("code", {}, v.chaine.tete)),
      bouton("verifier", () => verifierTout(v, verif), "second"), verif);
  },
  async flux() {
    const d = await appel("GET", "/flux");
    afficher(h("h1", {}, t("flux")), d.evenements.slice().reverse().map((e) => rangee(t("ev_" + e.type),
      e.montant != null ? ar(e.montant) : e.net != null ? ar(e.net) : "", [jma(e.date), e.tontine, e.membre || e.beneficiaire].filter(Boolean).join(" · "))));
  },
  async admin() {
    const d = await appel("GET", "/admin/ordres");
    afficher(h("h1", {}, t("ordres")), d.ordres.map((o) => h("div", { class: "carte" },
      h("strong", {}, `${ar(o.montant)} → ${o.telephone}`), h("div", { class: "doux" }, `${o.type} · ${o.tontine_id} · ${o.tour || o.declaration_id}`),
      formulaire([...champ("ref" + (o.tour || o.declaration_id), "ref_orange"), h("button", { type: "submit" }, t("envoyer"))], async (x) => {
        const ref = Object.values(x)[0];
        const chemin = o.type === "versement" ? `/admin/versements/${o.tontine_id}/${o.tour}` : `/admin/remboursements/${o.tontine_id}/${o.declaration_id}`;
        await appel("POST", chemin, { reference_orange: ref }); router();
      }))));
  },
};

async function verifierTout(v, zone) {
  const j = await appel("GET", `/tontines/${v.id}/journal`);
  let prec = j.genese, ok = true;
  for (const m of j.maillons) {
    const calc = await sha256hex(`${prec}|${m.seq}|${m.chaine}|${m.type}|${m.contenu}`);
    if (m.empreinte_prec !== prec || calc !== m.empreinte) { ok = false; break; }
    prec = m.empreinte;
  }
  if (ok && v.chaine.ancre) {   // la tête ancrée (S3, Object Lock) doit figurer dans la chaîne recalculée
    const a = j.maillons[v.chaine.ancre.seq - 1];
    ok = !!a && a.empreinte === v.chaine.ancre.empreinte;
  }
  let tirages = true;           // F8 : ordre des tours, bénéficiaire = restants[graine mod |restants|]
  for (const x of v.tirages) {
    const base = `akandray/tirage/v1|${v.id}|${x.tour}|${x.ronde_balise}|${x.alea}`;
    const g = BigInt("0x" + (await sha256hex(base + "|1")) + (await sha256hex(base + "|2")));
    tirages = tirages && x.restants[Number(g % BigInt(x.restants.length))] === x.beneficiaire_id;
  }
  zone.replaceChildren(message(ok ? t("chaine_ok") : t("chaine_ko"), ok ? "ok" : "alerte"),
    v.tirages.length ? message((tirages ? "✓ " : "✗ ") + t("tirage_ok"), tirages ? "ok" : "alerte") : "");
}

async function repondre(inv, accepte) { await appel("POST", `/invitations/${inv}/reponse`, { accepte }); router(); }

function traduireStatique() {
  document.documentElement.lang = langue;
  document.querySelectorAll("[data-t]").forEach((e) => (e.textContent = t(e.dataset.t)));
  document.getElementById("langue").textContent = langue === "mg" ? "FR" : "MG";
  document.getElementById("deconnexion").hidden = !sessionStorage.jeton;
}
async function router() {
  traduireStatique();
  const [, page, arg] = (location.hash || "#/").split("/");
  try {
    if (!sessionStorage.jeton && page !== "inscription") return vues.connexion();
    await (vues[page] || vues.accueil)(arg);
  } catch (e) {
    afficher(message(raison(e), "alerte"), h("a", { href: "#/" }, "←"));
  }
}
document.getElementById("langue").onclick = () => { langue = langue === "mg" ? "fr" : "mg"; localStorage.setItem("langue", langue); router(); };
document.getElementById("deconnexion").onclick = () => { delete sessionStorage.jeton; location.hash = "#/connexion"; router(); };
window.addEventListener("hashchange", router);
router();
