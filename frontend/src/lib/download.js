import api from "../api";
import { describeError } from "../errors";

// Download a file from the API. Errors come back as readable messages, even though the response is a blob.
export async function downloadFile(url, filename) {
  try {
    const { data } = await api.get(url, { responseType: "blob" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(data);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (error) {
    let shaped = error;
    if (error.response?.data instanceof Blob) {
      try {
        shaped = { response: { status: error.response.status, data: JSON.parse(await error.response.data.text()) } };
      } catch { /* not JSON; fall through to the generic message */ }
    }
    throw new Error(describeError(shaped, "Download failed. Please try again."));
  }
}