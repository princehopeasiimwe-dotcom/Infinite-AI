// Phone photos are often 4-10 MB. Shrink them in the browser before uploading: faster on mobile data,
// and well under the server's size limit. If the browser cannot decode the file, send it unchanged.
export async function shrinkImage(file, maxSide = 1800, quality = 0.85) {
  if (!file.type.startsWith("image/")) return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    return blob && blob.size < file.size ? new File([blob], "advert.jpg", { type: "image/jpeg" }) : file;
  } catch {
    return file;
  }
}