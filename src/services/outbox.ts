// Store drafts and compressed files only while an acknowledgement is outstanding.
// The Android bearer lives in the native keystore. No credential is written to IndexedDB.
export type Pending = {
  nonce: string
  thread: string
  text: string
  files: File[]
  ids: string[]
  run?: string
  submitted: boolean
}

async function transaction<T>(fn: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open('phonework-pending', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('turns')
    open.onerror = () => reject(open.error)
    open.onsuccess = () => {
      const db = open.result
      const tx = db.transaction('turns', 'readwrite')
      const request = fn(tx.objectStore('turns'))
      tx.oncomplete = () => { db.close(); resolve(request.result) }
      tx.onabort = () => { db.close(); reject(tx.error) }
    }
  })
}

export async function outbox(host: string, token: string, thread: string) {
  const encode = (text: string) => new TextEncoder().encode(text)
  const scope = JSON.stringify([host, thread])
  const hash = await crypto.subtle.digest('SHA-256', encode(JSON.stringify([scope, token])))
  const key = await crypto.subtle.importKey('raw', hash, 'AES-GCM', false, ['encrypt', 'decrypt'])
  const index = await crypto.subtle.digest('SHA-256', hash)
  async function seal(data: BufferSource) {
    const iv = crypto.getRandomValues(new Uint8Array(12))
    return {iv, data: await crypto.subtle.encrypt({name:'AES-GCM', iv}, key, data)}
  }
  type Block = Awaited<ReturnType<typeof seal>>
  const unseal = ({iv, data}: Block) => crypto.subtle.decrypt({name:'AES-GCM', iv}, key, data)
  return {
    async save(turn: Pending) {
      const files = turn.files.map(({name,type}) => ({name,type}))
      const meta = await seal(encode(JSON.stringify({...turn,files})))
      const contents = await Promise.all(turn.files.map(async f => seal(await f.arrayBuffer())))
      await transaction(store => store.put({meta,contents}, index))
    },
    async get(): Promise<Pending | null> {
      const entry = await transaction(store => store.get(index))
      if (!entry) return null
      const turn: Pending = JSON.parse(new TextDecoder().decode(await unseal(entry.meta)))
      turn.files = await Promise.all(turn.files.map(async ({name,type},i) =>
        new File([await unseal(entry.contents[i])],name,{type})))
      return turn
    },
    clear: () => transaction(store => store.delete(index)),
  }
}
