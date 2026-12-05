import * as fs from 'node:fs'
import * as http from 'node:http'
import * as path from 'node:path'

const MIME_TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.json': 'application/json; charset=utf-8',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
}

export function buildDesktopCspHeader(apiOrigin: string | null): string {
  const connectTarget = apiOrigin ? ` 'self' ${apiOrigin}` : " 'self'"
  return [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src${connectTarget}`,
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
  ].join('; ')
}

export interface LoopbackStaticServer {
  origin: string
  port: number
  close: () => Promise<void>
}

export function resolveSafeStaticAssetPath(distRoot: string, urlPathname: string): string | null {
  let cleanPath: string
  try {
    cleanPath = decodeURIComponent(urlPathname.split('?')[0] || '/')
  } catch {
    return null
  }
  if (cleanPath.includes('\0')) return null
  const trimmed = cleanPath.replace(/^\/+/, '')
  const candidate = path.resolve(distRoot, trimmed || 'index.html')
  const rel = path.relative(path.resolve(distRoot), candidate)
  if (rel.startsWith('..') || path.isAbsolute(rel)) {
    return null
  }
  return candidate
}

export async function startLoopbackStaticServer(options: {
  distDir: string
  getApiOrigin: () => string | null
  port?: number
}): Promise<LoopbackStaticServer> {
  const distRoot = path.resolve(options.distDir)
  const indexHtmlPath = path.join(distRoot, 'index.html')
  if (!fs.existsSync(indexHtmlPath)) {
    throw new Error(`Packaged frontend index.html not found at ${indexHtmlPath}`)
  }

  const server = http.createServer((req, res) => {
    const method = (req.method || 'GET').toUpperCase()
    if (method !== 'GET' && method !== 'HEAD') {
      res.writeHead(405, { 'Content-Type': 'text/plain; charset=utf-8' })
      res.end('Method Not Allowed')
      return
    }

    const reqPath = req.url || '/'
    const candidate = resolveSafeStaticAssetPath(distRoot, reqPath)
    if (!candidate) {
      res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' })
      res.end('Forbidden')
      return
    }

    let fileToServe = candidate
    const hasExtension = Boolean(path.extname(candidate))
    if (!fs.existsSync(fileToServe) || fs.statSync(fileToServe).isDirectory()) {
      if (hasExtension) {
        res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' })
        res.end('Not Found')
        return
      }
      fileToServe = indexHtmlPath
    }

    const ext = path.extname(fileToServe).toLowerCase()
    const contentType = MIME_TYPES[ext] || 'application/octet-stream'

    const headers: Record<string, string> = {
      'Content-Type': contentType,
      'Cache-Control': ext === '.html' ? 'no-store' : 'public, max-age=31536000, immutable',
      'X-Content-Type-Options': 'nosniff',
      'X-Frame-Options': 'DENY',
    }
    if (ext === '.html') {
      headers['Content-Security-Policy'] = buildDesktopCspHeader(options.getApiOrigin())
    }

    res.writeHead(200, headers)
    if (method === 'HEAD') {
      res.end()
      return
    }
    const stream = fs.createReadStream(fileToServe)
    stream.on('error', () => res.destroy())
    res.on('close', () => stream.destroy())
    stream.pipe(res)
  })

  await new Promise<void>((resolve, reject) => {
    server.once('error', reject)
    server.listen(options.port ?? 0, '127.0.0.1', () => {
      server.removeListener('error', reject)
      resolve()
    })
  })

  const addr = server.address()
  if (!addr || typeof addr === 'string') {
    throw new Error('Failed to obtain loopback port for desktop UI server.')
  }

  return {
    origin: `http://127.0.0.1:${addr.port}`,
    port: addr.port,
    close: () =>
      new Promise<void>((resolve) => {
        server.close(() => resolve())
        server.closeAllConnections()
      }),
  }
}
