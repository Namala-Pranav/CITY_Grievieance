/**
 * Client-side image resizer and compressor.
 * Downscales images exceeding maxDimension and compresses to JPEG to optimize
 * network transfer and vision model analysis latency while preserving high detail.
 *
 * @param {Blob|File} fileOrBlob - Input image file or blob
 * @param {number} maxDimension - Maximum width or height in pixels (default 1600)
 * @param {number} quality - JPEG compression quality 0.0 - 1.0 (default 0.85)
 * @returns {Promise<File>} Compressed File object
 */
export async function compressImage(fileOrBlob, maxDimension = 1600, quality = 0.85) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Failed to read image data"));
    reader.onload = (event) => {
      const img = new Image();
      img.onerror = () => reject(new Error("Failed to load image into canvas"));
      img.onload = () => {
        let { width, height } = img;

        // Calculate proportional scaling if dimensions exceed maxDimension
        if (width > maxDimension || height > maxDimension) {
          if (width > height) {
            height = Math.round((height * maxDimension) / width);
            width = maxDimension;
          } else {
            width = Math.round((width * maxDimension) / height);
            height = maxDimension;
          }
        }

        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;

        const ctx = canvas.getContext("2d");
        if (!ctx) {
          reject(new Error("Failed to initialize canvas context for image compression"));
          return;
        }

        // Draw and compress image
        ctx.drawImage(img, 0, 0, width, height);

        canvas.toBlob(
          (blob) => {
            if (!blob) {
              reject(new Error("Canvas toBlob compression failed"));
              return;
            }
            const filename = fileOrBlob.name
              ? fileOrBlob.name.replace(/\.[^/.]+$/, ".jpg")
              : "camera_capture.jpg";
            const compressedFile = new File([blob], filename, {
              type: "image/jpeg",
              lastModified: Date.now(),
            });
            resolve(compressedFile);
          },
          "image/jpeg",
          quality
        );
      };
      img.src = event.target.result;
    };
    reader.readAsDataURL(fileOrBlob);
  });
}
