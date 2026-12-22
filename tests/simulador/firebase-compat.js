// Firebase SIMULADO (versión "compat", la de window.firebase) para el agente de testing.
// Reemplaza a firebase-app-compat.js; firebase-firestore-compat.js se sirve vacío.
// Datos en memoria: window.__SIM.docs = { "coleccion/id": {...} }. Nunca se conecta a internet.
(() => {
  const SIM = (window.__SIM = window.__SIM || {}); SIM.docs = SIM.docs || {}; SIM.escrituras = SIM.escrituras || [];
  const clon = v => JSON.parse(JSON.stringify(v)), TS = "__ts_sim__", oyentes = new Set();
  const err = (code, m) => Object.assign(new Error(m || code), { code });
  class Timestamp {
    constructor(s, n) { this._ms = s * 1000 + Math.floor((n || 0) / 1e6); this.seconds = Math.floor(this._ms / 1000); this.nanoseconds = 0; }
    static fromMillis(ms) { return new Timestamp(ms / 1000); } static fromDate(d) { return new Timestamp(d.getTime() / 1000); } static now() { return new Timestamp(Date.now() / 1000); }
    toDate() { return new Date(this._ms); } toMillis() { return this._ms; } valueOf() { return String(this._ms).padStart(15, "0"); }
  }
  const FV = { serverTimestamp: () => ({ __st: 1 }), delete: () => ({ __del: 1 }), arrayUnion: (...v) => ({ __au: v }), arrayRemove: (...v) => ({ __ar: v }), increment: n => ({ __inc: n }) };
  const revivir = v => v && typeof v === "object" ? (v[TS] ? Timestamp.fromMillis(v[TS]) : Array.isArray(v) ? v.map(revivir) : Object.fromEntries(Object.entries(v).map(([k, x]) => [k, revivir(x)]))) : v;
  const guardable = (v, prev) => {
    if (!v || typeof v !== "object") return v;
    if (v instanceof Date) return { [TS]: v.getTime() };
    if (v instanceof Timestamp) return { [TS]: v._ms };
    if (v.__st) return { [TS]: Date.now() };
    if (v.__del) return undefined;
    if (v.__au) return [...new Set([...(Array.isArray(prev) ? prev : []), ...v.__au])];
    if (v.__ar) return (Array.isArray(prev) ? prev : []).filter(x => !v.__ar.includes(x));
    if (v.__inc !== undefined) return (typeof prev === "number" ? prev : 0) + v.__inc;
    if (Array.isArray(v)) return v.map(x => guardable(x));
    const o = {}; for (const k in v) { const g = guardable(v[k], prev && prev[k]); if (g !== undefined) o[k] = g; } return o;
  };
  const padre = p => p.split("/").slice(0, -1).join("/");
  const notificar = () => oyentes.forEach(o => setTimeout(o, 0));
  const snapDoc = (path, d) => ({ id: path.split("/").pop(), ref: docRef(path), exists: d !== undefined, data: () => (d === undefined ? undefined : revivir(clon(d))), get: k => (d ? revivir(clon(d))[k] : undefined), metadata: { fromCache: false, hasPendingWrites: false } });
  const cumple = (d, c) => { const x = c.f.split(".").reduce((o, k) => (o == null ? o : o[k]), d), v = c.v instanceof Timestamp ? Timestamp.fromMillis(c.v._ms) : c.v;
    const a = x && x[TS] ? x[TS] : x, b = v instanceof Timestamp ? v._ms : v instanceof Date ? v.getTime() : v;
    switch (c.op) { case "==": return a === b; case "!=": return a !== b; case "in": return b.includes(a); case "array-contains": return Array.isArray(a) && a.includes(b);
      case ">": return a > b; case ">=": return a >= b; case "<": return a < b; case "<=": return a <= b; } return true; };
  function evaluar(path, cons) {
    let f = Object.entries(SIM.docs).filter(([p]) => padre(p) === path);
    cons.filter(c => c.t === "w").forEach(c => (f = f.filter(([, d]) => cumple(d, c))));
    cons.filter(c => c.t === "o").forEach(c => f.sort(([, a], [, b]) => { const x = a[c.f] && a[c.f][TS] || a[c.f], y = b[c.f] && b[c.f][TS] || b[c.f]; return (x > y ? 1 : x < y ? -1 : 0) * (c.dir === "desc" ? -1 : 1); }));
    cons.filter(c => c.t === "l").forEach(c => (f = f.slice(0, c.n)));
    return f;
  }
  function snapQuery(path, cons, previo) {
    const filas = evaluar(path, cons), docs = filas.map(([p, d]) => snapDoc(p, d)), actual = new Map(filas.map(([p, d]) => [p, JSON.stringify(d)])), ch = [];
    actual.forEach((v, p) => { if (!previo.has(p)) ch.push({ type: "added", doc: snapDoc(p, SIM.docs[p]) }); else if (previo.get(p) !== v) ch.push({ type: "modified", doc: snapDoc(p, SIM.docs[p]) }); });
    previo.forEach((v, p) => { if (!actual.has(p)) ch.push({ type: "removed", doc: snapDoc(p, JSON.parse(v)) }); });
    return { snap: { docs, size: docs.length, empty: !docs.length, forEach: f => docs.forEach(f), docChanges: () => ch, metadata: { fromCache: false, hasPendingWrites: false } }, actual };
  }
  const anotar = (op, path, data) => SIM.escrituras.push({ op, path, data: data === undefined ? undefined : clon(guardable(data)) });
  const escribir = (path, data, merge) => { const prev = SIM.docs[path], n = guardable(data, merge ? prev : undefined);
    if (merge) { const r = Object.assign({}, prev || {}, n); for (const k in data) if (data[k] && data[k].__del) delete r[k]; SIM.docs[path] = r; } else SIM.docs[path] = n; };
  function docRef(path) {
    const r = {
      id: path.split("/").pop(), path,
      collection: sub => colRef(path + "/" + sub),
      async get() { return snapDoc(path, SIM.docs[path]); },
      async set(data, o) { anotar(o && o.merge ? "merge" : "set", path, data); escribir(path, data, o && o.merge); notificar(); },
      async update(data) { if (!SIM.docs[path]) throw err("not-found", "No existe " + path); anotar("update", path, data); escribir(path, data, true); notificar(); },
      async delete() { anotar("delete", path); delete SIM.docs[path]; notificar(); },
      onSnapshot(a, b, c) { const next = typeof a === "function" ? a : b, error = typeof a === "function" ? b : c; let ult, vivo = true;
        const o = () => { if (!vivo) return; const d = SIM.docs[path], k = JSON.stringify(d); if (k === ult) return; ult = k; try { next(snapDoc(path, d)); } catch (e) { console.error(e); } };
        oyentes.add(o); setTimeout(o, 0); return () => { vivo = false; oyentes.delete(o); }; }
    };
    return r;
  }
  function consulta(path, cons) {
    return {
      where: (f, op, v) => consulta(path, cons.concat({ t: "w", f, op, v })),
      orderBy: (f, dir) => consulta(path, cons.concat({ t: "o", f, dir: dir || "asc" })),
      limit: n => consulta(path, cons.concat({ t: "l", n })),
      async get() { return snapQuery(path, cons, new Map()).snap; },
      onSnapshot(a, b, c) { const next = typeof a === "function" ? a : b; let prev = new Map(), vivo = true;
        const o = () => { if (!vivo) return; const r = snapQuery(path, cons, prev); if (prev.size && !r.snap.docChanges().length) return; prev = r.actual; try { next(r.snap); } catch (e) { console.error(e); } };
        oyentes.add(o); setTimeout(o, 0); return () => { vivo = false; oyentes.delete(o); }; }
    };
  }
  function colRef(path) { return Object.assign(consulta(path, []), { id: path.split("/").pop(), path, doc: id => docRef(path + "/" + (id || Math.random().toString(36).slice(2, 12))), async add(d) { const r = docRef(path + "/" + Math.random().toString(36).slice(2, 12)); await r.set(d); return r; } }); }
  const db = {
    collection: colRef, doc: p => docRef(p), settings() { }, enablePersistence: async () => { },
    batch() { const ops = []; const b = { set(r, d, o) { ops.push(() => r.set(d, o)); return b; }, update(r, d) { ops.push(() => r.update(d)); return b; }, delete(r) { ops.push(() => r.delete()); return b; }, async commit() { for (const f of ops) await f(); } }; return b; },
    async runTransaction(fn) { return fn({ get: r => r.get(), set(r, d, o) { r.set(d, o); }, update(r, d) { r.update(d); }, delete(r) { r.delete(); } }); }
  };
  const firestore = () => db; Object.assign(firestore, { FieldValue: FV, Timestamp, CACHE_SIZE_UNLIMITED: -1 });
  const apps = [];
  window.firebase = { apps, initializeApp(cfg, name) { const a = { name: name || "[DEFAULT]", options: cfg || {}, firestore }; apps.push(a); return a; }, app: () => apps[0], firestore };
})();
