import http from 'node:http';
import {readFile, realpath} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createStudioService} from './studio-service.mjs';

const root = fileURLToPath(new URL('.', import.meta.url));
const port = Number(process.env.PORT ?? 4173);
const studio = await createStudioService();
const types = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8'};

function allowed(pathname) {
  return pathname === '/studio' || pathname === '/studio.html' || pathname === '/studio.css' || pathname.startsWith('/dist/') || pathname.startsWith('/node_modules/three/build/') || pathname.startsWith('/node_modules/three/examples/jsm/');
}

export async function startStudioServer() {
  const server = http.createServer(async (req, res) => {
    try {
      const host = req.headers.host;
      const origin = 'http://' + host;
      if (!host || !host.startsWith('127.0.0.1:')) { res.writeHead(403); res.end('Host denied'); return; }
      if (req.url?.includes('..') || req.url?.includes('%') || req.url?.includes('\\') || !req.url?.startsWith('/')) { res.writeHead(403); res.end('Path denied'); return; }
      const url = new URL(req.url, origin);
      req.socket?.setTimeout(120000);
      if (await studio.handle(req, res, url)) return;
      if (req.method !== 'GET' || !allowed(url.pathname)) { res.writeHead(404, {'Content-Type': 'application/json; charset=utf-8'}); res.end(JSON.stringify({error: 'Not found'})); return; }
      const pathname = url.pathname === '/studio' ? '/studio.html' : url.pathname;
      const target = path.resolve(root, '.' + pathname);
      if (!target.startsWith(root) || !types[path.extname(target)]) { res.writeHead(403); res.end('Path denied'); return; }
      const resolved = await realpath(target);
      if (!resolved.startsWith(root)) { res.writeHead(403); res.end('Path denied'); return; }
      const content = await readFile(resolved);
      res.writeHead(200, {'Content-Type': types[path.extname(target)], 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'});
      res.end(content);
    } catch (error) {
      if (!res.headersSent) { res.writeHead(error?.code === 'ENOENT' ? 404 : 500, {'Content-Type': 'application/json; charset=utf-8'}); res.end(JSON.stringify({error: error instanceof Error ? error.message : String(error)})); }
      else res.end();
    }
  });
  server.requestTimeout = 0;
  await new Promise(resolve => server.listen(port, '127.0.0.1', resolve));
  const address = server.address();
  const url = 'http://127.0.0.1:' + address.port;
  console.log(JSON.stringify({url, studio: true, exporter: studio.executable ? 'ready' : 'unavailable', python: null}));
  return {url, server, studio};
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const started = await startStudioServer();
  const shutdown = async () => { started.server.close(); await started.studio.dispose(); };
  process.on('SIGINT', () => void shutdown());
  process.on('SIGTERM', () => void shutdown());
}
