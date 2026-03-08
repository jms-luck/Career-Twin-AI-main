import { defineConfig, loadEnv, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import type { IncomingMessage, ServerResponse } from 'http'

// ─── Azure TTS proxy ───────────────────────────────────────────────────────
// Translates Google Cloud TTS JSON format (used by TalkingHead) to Azure
// Speech Service REST API calls, so we don't need to patch TalkingHead.
function azureTtsProxy(): Plugin {
  let azureKey = ''
  let azureRegion = 'eastus'

  return {
    name: 'azure-tts-proxy',
    configResolved(config) {
      const env = loadEnv(config.mode, config.envDir || process.cwd(), '')
      azureKey = env.VITE_AZURE_TTS_KEY || ''
      azureRegion = env.VITE_AZURE_TTS_REGION || 'eastus'
      if (azureKey) {
        console.log(`[azure-tts] Key loaded (${azureKey.slice(0, 6)}…), region: ${azureRegion}`)
      } else {
        console.warn('[azure-tts] WARNING: VITE_AZURE_TTS_KEY not found in .env!')
      }
    },
    configureServer(server) {
      // ── Token endpoint: issues short-lived auth tokens so the Azure key
      //    stays server-side while the client uses the Speech SDK directly.
      server.middlewares.use('/api/tts-token', (req: IncomingMessage, res: ServerResponse, next: () => void) => {
        if (req.method !== 'GET') { next(); return }
        ;(async () => {
          try {
            if (!azureKey) {
              res.writeHead(500, { 'Content-Type': 'application/json' })
              res.end(JSON.stringify({ error: 'VITE_AZURE_TTS_KEY not set' }))
              return
            }
            const tokenUrl = `https://${azureRegion}.api.cognitive.microsoft.com/sts/v1.0/issueToken`
            const tokenRes = await fetch(tokenUrl, {
              method: 'POST',
              headers: {
                'Ocp-Apim-Subscription-Key': azureKey,
                'Content-Type': 'application/x-www-form-urlencoded',
              },
            })
            if (!tokenRes.ok) {
              const err = await tokenRes.text()
              console.error('[azure-tts] Token error:', tokenRes.status, err)
              res.writeHead(tokenRes.status, { 'Content-Type': 'application/json' })
              res.end(JSON.stringify({ error: `Token error ${tokenRes.status}` }))
              return
            }
            const token = await tokenRes.text()
            res.writeHead(200, { 'Content-Type': 'application/json' })
            res.end(JSON.stringify({ token, region: azureRegion }))
          } catch (err) {
            console.error('[azure-tts] Token proxy error:', err)
            res.writeHead(500, { 'Content-Type': 'application/json' })
            res.end(JSON.stringify({ error: String(err) }))
          }
        })()
      })
    },
  }
}

/** Stub code for meshopt decoder (used by both Vite plugin and esbuild plugin) */
const MESHOPT_STUB = `
const MeshoptDecoder = {
  ready: Promise.resolve(),
  supported: true,
  decode(target, count, size, source, mode) {
    throw new Error('MeshoptDecoder: runtime loading required. Model uses meshopt compression.');
  },
  decodeGltfBuffer(target, count, size, source, mode) {
    throw new Error('MeshoptDecoder: runtime loading required. Model uses meshopt compression.');
  },
};
export { MeshoptDecoder };
`

const MESHOPT_VIRTUAL_ID = '\0meshopt-decoder-stub'

/**
 * Vite plugin to handle Three.js meshopt_decoder.module.js which contains
 * embedded WASM binary data that neither Rollup nor esbuild can parse.
 * Uses resolveId to redirect the import to a virtual module before any
 * loading/transform step touches the binary file.
 */
function meshoptFix(): Plugin {
  return {
    name: 'meshopt-null-byte-fix',
    enforce: 'pre',
    resolveId(source) {
      if (source.includes('meshopt_decoder.module')) {
        return MESHOPT_VIRTUAL_ID
      }
    },
    load(id) {
      if (id === MESHOPT_VIRTUAL_ID) {
        return MESHOPT_STUB
      }
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [meshoptFix(), azureTtsProxy(), react()],
  resolve: {
    // Force all "three" imports (including three/addons/*) to resolve from
    // this project's node_modules, not from the symlinked TalkingHead location
    dedupe: ['three'],
    preserveSymlinks: false,
  },
  server: {
    fs: {
      // Allow serving files from the symlinked TalkingHead package
      allow: ['../TalkingHead', '.'],
    },
    proxy: {
      // Proxy RAG backend endpoints to FastAPI (uvicorn on port 8001)
      '/upload': 'http://127.0.0.1:8001',
      '/chat': 'http://127.0.0.1:8001',
      '/lesson': 'http://127.0.0.1:8001',
      '/session': 'http://127.0.0.1:8001',
      '/sessions': 'http://127.0.0.1:8001',
      '/speaking-evaluator': {
        target: 'http://127.0.0.1:8001',
        timeout: 300000,
      },
      // Auth backend (port 8001)
      '/api/auth': 'http://127.0.0.1:8001',
      '/api/interview': 'http://127.0.0.1:8001',
    },
    watch: {
      // Ignore everything outside the project directory to prevent crashes
      // from MecanumBotController build artifacts in the parent folder
      ignored: [
        (path: string) => {
          const normalized = path.replace(/\\/g, '/');
          // Allow the project itself and the symlinked TalkingHead package
          if (normalized.includes('/web-controller/') || normalized.includes('/TalkingHead/')) return false;
          // Allow node_modules resolution
          if (normalized.includes('/node_modules/')) return false;
          // Ignore everything else outside the project (MecanumBotController, etc.)
          if (normalized.includes('/nephele/') && !normalized.includes('/web-controller')) return true;
          return false;
        },
      ],
    },
  },
  optimizeDeps: {
    include: ['three'],
    // Exclude TalkingHead from pre-bundling so its dynamic imports
    // (lipsync modules, playback worklet) resolve correctly at runtime
    exclude: ['@met4citizen/talkinghead'],
    // esbuild plugin to handle meshopt_decoder during dev pre-bundling
    esbuildOptions: {
      plugins: [
        {
          name: 'meshopt-esbuild-fix',
          setup(build) {
            // Intercept resolution to redirect to a virtual module
            build.onResolve({ filter: /meshopt_decoder\.module/ }, () => ({
              path: 'meshopt-stub',
              namespace: 'meshopt-stub',
            }))
            // Serve the stub content for the virtual module
            build.onLoad({ filter: /.*/, namespace: 'meshopt-stub' }, () => ({
              contents: MESHOPT_STUB,
              loader: 'js',
            }))
          },
        },
      ],
    },
  },
})
