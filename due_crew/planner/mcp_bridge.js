#!/usr/bin/env node
// Due Crew's AI app bridge (3.11.6, Labs): mcp_shim.py's job for an app that brings Node (Claude's desktop
// app does): each JSON-RPC line on stdin goes to the add-on's local server in Anki, each answer comes back
// as one line on stdout. Node's own modules only; it logs nothing, the token least of all.
//   node index.js PORT      (the token in DUE_CREW_MCP_TOKEN)
'use strict';
const http = require('http');
const readline = require('readline');

const port = parseInt(process.argv[2] || process.env.DUE_CREW_MCP_PORT || '0', 10);
const token = process.env.DUE_CREW_MCP_TOKEN || '';
const TIMEOUT = 180000;

function say(words) { process.stderr.write('due-crew: ' + words + '\n'); }
function waiting(msg) {
  return (Array.isArray(msg) ? msg : [msg]).filter((m) => m && typeof m === 'object' && 'id' in m && 'method' in m).map((m) => m.id);
}
function errors(msg, words) {
  const errs = waiting(msg).map((id) => ({ jsonrpc: '2.0', id, error: { code: -32000, message: words } }));
  if (!errs.length) return [];
  return Array.isArray(msg) ? [errs] : errs;
}
function forward(line) {
  return new Promise((resolve) => {
    let msg;
    try { msg = JSON.parse(line); } catch (e) {
      return resolve([{ jsonrpc: '2.0', id: null, error: { code: -32700, message: "That isn't JSON." } }]);
    }
    const body = Buffer.from(line, 'utf8');
    const req = http.request({
      host: '127.0.0.1', port, path: '/mcp?app=claude', method: 'POST', timeout: TIMEOUT,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream',
        Authorization: 'Bearer ' + token, 'Content-Length': body.length },
    }, (res) => {
      const parts = [];
      res.on('data', (c) => parts.push(c));
      res.on('end', () => {
        const text = Buffer.concat(parts).toString('utf8');
        if (res.statusCode === 202 || !text.trim()) return resolve([]);
        if (res.statusCode >= 400) {
          const words = { 401: "Due Crew's key doesn't match. Add it again from Anki (You › AI).",
            403: 'Due Crew turned this away: it takes requests from this computer only.',
            413: "That's more than Due Crew takes at once." }[res.statusCode] || ('Due Crew answered ' + res.statusCode + '.');
          say(words);
          return resolve(errors(msg, words));
        }
        try { resolve([JSON.parse(text)]); } catch (e) { resolve(errors(msg, "Due Crew's answer didn't read.")); }
      });
    });
    const down = () => {
      const words = "Anki isn't running, or the AI switch is off in it (You › AI).";
      say(words);
      resolve(errors(msg, words));
    };
    req.on('timeout', () => req.destroy());
    req.on('error', down);
    req.end(body);
  });
}

if (!port || !token) {
  say('it needs the port and the key: add it again from Anki (You › AI).');
  process.exit(2);
}
let chain = Promise.resolve();
readline.createInterface({ input: process.stdin, terminal: false }).on('line', (line) => {
  if (!line.trim()) return;
  chain = chain.then(() => forward(line.trim())).then((answers) => {
    for (const a of answers) process.stdout.write(JSON.stringify(a) + '\n');
  });
}).on('close', () => chain.then(() => process.exit(0)));
