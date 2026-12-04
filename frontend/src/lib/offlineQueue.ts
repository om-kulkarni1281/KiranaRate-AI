export interface QueuedOfflineUpload {
  id: string;
  name: string;
  type: string;
  lastModified: number;
  createdAt: number;
  bytes: ArrayBuffer;
}

const DB_NAME = "kiranaiq_offline_uploads";
const STORE_NAME = "uploads";
const memoryFallback = new Map<string, QueuedOfflineUpload>();

function hasIndexedDb(): boolean {
  return typeof indexedDB !== "undefined";
}

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function readFileBytes(file: File): Promise<ArrayBuffer> {
  if (typeof file.arrayBuffer === "function") {
    return file.arrayBuffer();
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve((reader.result as ArrayBuffer) ?? new ArrayBuffer(0));
    reader.onerror = () => reject(reader.error ?? new Error("Failed to read file bytes"));
    reader.readAsArrayBuffer(file);
  });
}

export async function enqueueOfflineUpload(file: File): Promise<QueuedOfflineUpload> {
  const bytes = await readFileBytes(file);
  const item: QueuedOfflineUpload = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
    name: file.name,
    type: file.type || "image/jpeg",
    lastModified: file.lastModified || Date.now(),
    createdAt: Date.now(),
    bytes,
  };

  if (!hasIndexedDb()) {
    memoryFallback.set(item.id, item);
    return item;
  }

  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put(item);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
  return item;
}

export async function listOfflineUploads(): Promise<QueuedOfflineUpload[]> {
  if (!hasIndexedDb()) {
    return Array.from(memoryFallback.values()).sort((a, b) => a.createdAt - b.createdAt);
  }
  const db = await openDb();
  const rows = await new Promise<QueuedOfflineUpload[]>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const req = tx.objectStore(STORE_NAME).getAll();
    req.onsuccess = () => resolve((req.result as QueuedOfflineUpload[]) ?? []);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return rows.sort((a, b) => a.createdAt - b.createdAt);
}

export async function removeOfflineUpload(id: string): Promise<void> {
  if (!hasIndexedDb()) {
    memoryFallback.delete(id);
    return;
  }
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

export async function flushOfflineUploads(
  uploadFn: (file: File) => Promise<unknown>,
): Promise<{ synced: number; failed: number }> {
  const items = await listOfflineUploads();
  let synced = 0;
  let failed = 0;
  for (const item of items) {
    try {
      const file = new File([item.bytes], item.name, {
        type: item.type,
        lastModified: item.lastModified,
      });
      await uploadFn(file);
      await removeOfflineUpload(item.id);
      synced += 1;
    } catch {
      failed += 1;
    }
  }
  return { synced, failed };
}
