// G9.1 (b): runs the page's own script with a planted document, fetch and timers, and says how many requests it
// sent before and after the first answer that was not this server's snapshot. Started only by tests/test_page.py.
"use strict";
const fs = require("fs");
const vm = require("vm");
const [, , scriptPath, answersJson, snapPath, open] = process.argv;
const answers = JSON.parse(answersJson);
// a planted snapshot for "ok" when a third argument names one (G9.7), else an empty one
const SNAP = snapPath ? JSON.parse(fs.readFileSync(snapPath, "utf8"))
  : { tool: "windstorm-machine-dashboard", format: 1, at: 1800000000, panels: {} };

function el(tag) {
  return { tag, heard: {}, addEventListener(what, fn) { this.heard[what] = fn; }, focus() {}, textContent: "", className: "", style: {}, childNodes: [], append(...k) { this.childNodes.push(...k); },
           replaceChildren(...k) { this.childNodes = k; } };
}
const byId = { age: el(), beside: el(), panels: el() };
const timers = [];
const intervals = new Map();
let nextId = 1;
let fetches = 0, badAt = null;

function answer(kind) {
  if (kind === "reject") return Promise.reject(new TypeError("Failed to fetch"));
  const body = { ok: () => SNAP, nosnap: () => ({ tool: SNAP.tool, format: 1, "no snapshot": true }),
                 unread: () => ({ tool: SNAP.tool, format: 1, "not read": true }),
                 other: () => ({ hello: "another program" }), format2: () => ({ ...SNAP, format: 2 }),
                 status: () => SNAP }[kind];  // a 500 whose body reads as a snapshot: only the status says it is not one
  const status = kind === "status" ? 500 : 200;
  return Promise.resolve({ ok: status === 200, status, redirected: false,
    json: () => kind === "notjson" ? Promise.reject(new SyntaxError("not JSON")) : Promise.resolve(body()) });
}

const sandbox = {
  document: { getElementById: id => byId[id], createElement: tag => el(tag) },
  fetch: (url, init) => {
    const kind = answers[Math.min(fetches, answers.length - 1)];
    fetches += 1;
    if (badAt === null && !["ok", "nosnap", "unread"].includes(kind)) badAt = fetches;
    return answer(kind);
  },
  setTimeout: (fn, ms) => { const id = nextId++; timers.push([id, fn]); return id; },
  clearTimeout: id => { const i = timers.findIndex(t => t[0] === id); if (i >= 0) timers.splice(i, 1); },
  setInterval: (fn, ms) => { const id = nextId++; intervals.set(id, fn); return id; },
  clearInterval: id => { intervals.delete(id); },
  Node: function Node() {},  // the planted elements are not Nodes: the page's rows get text, never a node, here
  Date, Math, JSON, String, Number, Object, Array, Promise, console,
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(scriptPath, "utf8"), sandbox);

(async () => {
  for (let round = 0; round < 40; round++) {
    await new Promise(r => setImmediate(r));
    const due = timers.splice(0, timers.length).map(t => t[1]).concat([...intervals.values()]);
    for (const fn of due) { try { fn(); } catch (e) { /* the page's own fault shows as a count */ } }
  }
  await new Promise(r => setImmediate(r));
  const texts = [];
  const walk = n => { if (n && typeof n === "object") { if (n.textContent) texts.push(n.textContent); (n.childNodes || []).forEach(walk); } };
  walk(byId.panels);
  const opened = [];
  if (open) {  // row D208: a person's click on the line, and the readings that are drawn after it
    const line = (n = byId.panels) => n.tag === "details" ? n : (n.childNodes || []).map(k => line(k)).find(Boolean);
    const click = () => { const x = line(); x.open = !x.open; x.heard.toggle(); };
    const next = async () => { SNAP.at += 5; const due = timers.splice(0, timers.length); for (const [, fn] of due) fn();
      for (let i = 0; i < 9; i++) await new Promise(r => setImmediate(r)); };
    const say = () => opened.push(line().open === true, line().childNodes[0].textContent.split(": ")[1]);
    say(); click(); say(); await next(); say(); click(); say(); await next(); say();
  }
  process.stdout.write(JSON.stringify({ opened, fetches, badAt, age: byId.age.textContent, beside: byId.beside.textContent, texts }) + "\n");
})();
