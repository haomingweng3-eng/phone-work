// Cordis plugin for sdk-minimal. Only the parent runner executes tools.
import { createInterface } from 'node:readline'
import { randomUUID } from 'node:crypto'

export default function apply(ctx) {
  const input = createInterface({ input: process.stdin })
  const installed = new Set()
  const pending = new Map()
  const attachments = ctx.get('attachments')
  const notify = (method, params) =>
    process.stdout.write(JSON.stringify({ jsonrpc: '2.0', method, params }) + '\n')

  ctx.tools.guard(({ name }) => installed.has(name) ? undefined : 'Use the workstation tools only')
  function bind({ name, description, parameters }) {
    if (installed.has(name)) return
    ctx.tools.register({
      name, description, parameters,
      output: {
        schema: {
          type: 'object',
          required: ['text','images'],
          properties: {
            text: { type: 'string' },
            images: { type: 'array', items: { type: 'object', additionalProperties: true } },
          },
        },
        render: (_, value) => [
          { type: 'text', text: value.text },
          ...value.images.map(attachment => ({ type: 'image', attachment })),
        ],
      },
      async execute(args, { signal }) {
        signal.throwIfAborted()
        const id = randomUUID()
        const { promise, resolve, reject } = Promise.withResolvers()
        const abort = () => reject(signal.reason)
        pending.set(id, resolve)
        signal.addEventListener('abort', abort, { once: true })
        try {
          notify('phonework.call', { id, name, args })
          const result = await promise
          const images = []
          for (const image of result.images ?? []) {
            signal.throwIfAborted()
            images.push(await attachments.saveImage({
              data: Buffer.from(image.data, 'base64'),
              mediaType: image.mimeType,
              name: 'screen.jpg',
            }))
          }
          return { text: result.text, images }
        } finally {
          pending.delete(id)
          signal.removeEventListener('abort', abort)
        }
      },
    })
    installed.add(name)
  }

  input.on('line', line => {
    const { method, params } = JSON.parse(line)
    if (method === 'phonework.bind') {
      for (const tool of params.tools) bind(tool)
      notify('phonework.bound', { count: installed.size })
    } else if (method === 'phonework.result') {
      pending.get(params.id)?.(params)
    }
  })
  ctx.on('dispose', () => input.close())
}
