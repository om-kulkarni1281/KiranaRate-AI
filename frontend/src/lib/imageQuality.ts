/** Lightweight client-side pre-upload image resolution & brightness check. */

export async function checkImageQuality(file: File): Promise<string | null> {
  if (!file.type.startsWith("image/")) return null;
  if (typeof URL === "undefined" || typeof URL.createObjectURL !== "function") return null;

  return new Promise((resolve) => {
    const objectUrl = URL.createObjectURL(file);
    const img = new Image();
    const cleanup = () => URL.revokeObjectURL(objectUrl);

    img.onload = () => {
      try {
        if (img.naturalWidth < 400 || img.naturalHeight < 400) {
          cleanup();
          resolve(
            `${file.name} has low resolution (${img.naturalWidth}x${img.naturalHeight}). Retake closer for better OCR accuracy.`,
          );
          return;
        }
        const canvas = document.createElement("canvas");
        canvas.width = 48;
        canvas.height = 48;
        const ctx = canvas.getContext("2d");
        if (ctx) {
          ctx.drawImage(img, 0, 0, 48, 48);
          const data = ctx.getImageData(0, 0, 48, 48).data;
          let sum = 0;
          const pixels = data.length / 4;
          for (let i = 0; i < data.length; i += 4) {
            sum += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
          }
          const avgLum = sum / Math.max(1, pixels);
          if (avgLum < 45) {
            cleanup();
            resolve(`${file.name} looks very dark. Consider retaking in brighter lighting.`);
            return;
          }
        }
      } catch {
        // Ignore canvas errors in headless/restricted environments
      }
      cleanup();
      resolve(null);
    };

    img.onerror = () => {
      cleanup();
      resolve(null);
    };
    img.src = objectUrl;
  });
}
