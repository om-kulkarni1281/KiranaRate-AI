import { describe, expect, it, vi } from "vitest";
import {
  enqueueOfflineUpload,
  flushOfflineUploads,
  listOfflineUploads,
  removeOfflineUpload,
} from "@/lib/offlineQueue";

describe("Offline Bill Upload Queue", () => {
  it("enqueues, lists, flushes, and removes queued files", async () => {
    const f1 = new File(["bill-bytes-1"], "bill1.png", { type: "image/png" });
    const f2 = new File(["bill-bytes-2"], "bill2.jpg", { type: "image/jpeg" });

    const q1 = await enqueueOfflineUpload(f1);
    const q2 = await enqueueOfflineUpload(f2);
    const queued = await listOfflineUploads();
    expect(queued.length).toBe(2);
    expect(queued.map((x) => x.name)).toEqual(["bill1.png", "bill2.jpg"]);

    await removeOfflineUpload(q1.id);
    expect((await listOfflineUploads()).map((x) => x.id)).toEqual([q2.id]);

    const uploader = vi.fn().mockResolvedValue({ invoice_uid: "INV-SYNC-1" });
    const result = await flushOfflineUploads(uploader);
    expect(result).toEqual({ synced: 1, failed: 0 });
    expect(uploader).toHaveBeenCalledTimes(1);
    expect(await listOfflineUploads()).toEqual([]);
  });
});
